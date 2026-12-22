import asyncio
import base64
import hashlib
import io
import json
from pathlib import Path
from urllib.parse import urlparse

import fitz  # PyMuPDF
import httpx
from PIL import Image, ImageOps

from app.config import settings
from app.models import ExtractedDocument

EXTRACTION_PROMPT = """You are a medical insurance claims document parser.
Analyze this claim document image and extract structured JSON matching this schema:
{
  "doc_type": "final_bill" | "discharge_summary" | "prescription" | "member_id" | "lab_report" | "other",
  "patient_name": string or null,
  "age": integer or null,
  "gender": string or null,
  "date_of_birth": "YYYY-MM-DD" or null,
  "policy_number": string or null,
  "admission_date": "YYYY-MM-DD" or null,
  "discharge_date": "YYYY-MM-DD" or null,
  "diagnosis": string or null,
  "is_accident": boolean,
  "is_day_care": boolean,
  "treatment_outside_india": boolean,
  "room_type": "normal" | "icu" | null,
  "room_rent_per_day": number or null,
  "room_days": integer or null,
  "bill_number": string or null,
  "stated_total": number or null,
  "line_items": [
    {
      "description": string,
      "category": "room_rent" | "nursing" | "doctor" | "surgeon" | "anaesthetist" | "ot" | "pharmacy" | "implants" | "consumables" | "diagnostics" | "non_payable" | "other",
      "amount": number
    }
  ],
  "tampering_notes": string or null
}

Rules:
- Categorize admission kit, toiletries, attendant charges, documentation charges, gloves, diet charges for attendant, telephone charges, and cosmetic charges as "non_payable".
- Parse all dates as YYYY-MM-DD.
- If you see signs of photo editing, mismatched fonts, overwritten numbers, or alteration, describe it briefly in "tampering_notes"; otherwise null.
- Return ONLY valid JSON.
"""


async def download_claim_files(urls: list[str], dest_dir: Path) -> list[Path]:
    paths: list[Path] = []
    async with httpx.AsyncClient(timeout=60.0, follow_redirects=True) as client:
        for idx, url in enumerate(urls):
            resp = await client.get(url)
            resp.raise_for_status()
            parsed = urlparse(url)
            name = Path(parsed.path).name or f"file_{idx}"
            out_path = dest_dir / f"{idx:02d}_{name}"
            out_path.write_bytes(resp.content)
            paths.append(out_path)
    return paths


def render_file_to_png_bytes(path: Path) -> list[bytes]:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        doc = fitz.open(path)
        pages = []
        for page in doc:
            pix = page.get_pixmap(dpi=200)
            pages.append(pix.tobytes("png"))
        return pages
    with Image.open(path) as img:
        oriented = ImageOps.exif_transpose(img).convert("RGB")
        buf = io.BytesIO()
        oriented.save(buf, format="PNG")
        return [buf.getvalue()]


def compute_dhash(png_bytes: bytes, hash_size: int = 8) -> str:
    with Image.open(io.BytesIO(png_bytes)) as img:
        gray = img.convert("L").resize((hash_size + 1, hash_size), Image.Resampling.LANCZOS)
        pixels = list(gray.getdata())
        bits = []
        for row in range(hash_size):
            offset = row * (hash_size + 1)
            for col in range(hash_size):
                bits.append("1" if pixels[offset + col] > pixels[offset + col + 1] else "0")
        return "".join(bits)


def hamming_distance(a: str, b: str) -> int:
    return sum(c1 != c2 for c1, c2 in zip(a, b))


async def _extract_with_gemini(image_bytes: bytes, filename: str, page_number: int) -> ExtractedDocument:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=settings.gemini_api_key)
    last_exc: Exception | None = None
    for attempt in range(4):
        try:
            response = await client.aio.models.generate_content(
                model=settings.gemini_model,
                contents=[
                    types.Part.from_bytes(data=image_bytes, mime_type="image/png"),
                    EXTRACTION_PROMPT,
                ],
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.0,
                ),
            )
            data = json.loads(response.text)
            data["filename"] = filename
            data["page_number"] = page_number
            return ExtractedDocument.model_validate(data)
        except Exception as exc:
            last_exc = exc
            msg = str(exc)
            if any(code in msg for code in ("503", "429", "UNAVAILABLE", "RESOURCE_EXHAUSTED")) and attempt < 3:
                await asyncio.sleep(2.0 * (2**attempt))
                continue
            raise
    raise last_exc  # type: ignore[misc]


async def _extract_with_openai(image_bytes: bytes, filename: str, page_number: int) -> ExtractedDocument:
    from openai import AsyncOpenAI

    client = AsyncOpenAI(api_key=settings.openai_api_key)
    b64 = base64.b64encode(image_bytes).decode("ascii")
    resp = await client.chat.completions.create(
        model=settings.openai_model,
        temperature=0.0,
        response_format={"type": "json_object"},
        messages=[
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": EXTRACTION_PROMPT},
                    {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
                ],
            }
        ],
    )
    data = json.loads(resp.choices[0].message.content or "{}")
    data["filename"] = filename
    data["page_number"] = page_number
    return ExtractedDocument.model_validate(data)


async def extract_documents(file_paths: list[Path]) -> tuple[list[ExtractedDocument], bool]:
    """Extract structured data from all claim files and detect within-claim duplicate pages."""
    seen_sha: set[str] = set()
    seen_dhashes: list[str] = []
    duplicate_detected = False
    docs: list[ExtractedDocument] = []

    for path in file_paths:
        pages = render_file_to_png_bytes(path)
        for idx, png_bytes in enumerate(pages):
            page_num = idx + 1
            sha = hashlib.sha256(png_bytes).hexdigest()
            dh = compute_dhash(png_bytes)
            if sha in seen_sha or any(hamming_distance(dh, prev) <= 4 for prev in seen_dhashes):
                duplicate_detected = True
                continue
            seen_sha.add(sha)
            seen_dhashes.append(dh)

            if settings.llm_provider.lower() == "openai":
                if not settings.openai_api_key:
                    raise RuntimeError("OPENAI_API_KEY is not configured")
                doc = await _extract_with_openai(png_bytes, path.name, page_num)
            else:
                if not settings.gemini_api_key:
                    raise RuntimeError("GEMINI_API_KEY is not configured")
                doc = await _extract_with_gemini(png_bytes, path.name, page_num)
            doc.sha256_hash = sha
            doc.phash = dh
            docs.append(doc)

    return docs, duplicate_detected
