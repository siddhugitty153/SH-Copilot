import asyncio
import base64
import hashlib
import io
import json
import re
from pathlib import Path
from urllib.parse import urlparse

import fitz  # PyMuPDF
import httpx
from PIL import Image, ImageOps

from app.config import settings
from app.models import ExtractedDocument

BATCH_EXTRACTION_PROMPT = """You are a medical insurance claims document parser.
You are given {count} document page images in order (page_index 0 to {last_idx}).
For EACH image, extract structured JSON matching this schema and return a JSON array of length {count} in the exact same order:
[
  {{
    "page_index": integer (0-based),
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
      {{
        "description": string,
        "category": "room_rent" | "nursing" | "doctor" | "surgeon" | "anaesthetist" | "ot" | "pharmacy" | "implants" | "consumables" | "diagnostics" | "non_payable" | "other",
        "amount": number
      }}
    ],
    "tampering_notes": string or null,
    "raw_hindi_text": string or null
  }}
]

Rules:
- Categorize admission kit, toiletries, attendant charges, documentation charges, gloves, diet charges for attendant, telephone charges, and cosmetic charges as "non_payable".
- Parse all dates as YYYY-MM-DD.
- If the document contains handwritten or printed Hindi (Devanagari), transcribe the Hindi text into "raw_hindi_text" and translate/transliterate patient_name, diagnosis, and line_items into English.
- If you see signs of photo editing, mismatched fonts, overwritten numbers, or alteration, describe it briefly in "tampering_notes"; otherwise null.
- Return ONLY a valid JSON array.
"""


async def download_claim_files(urls: list[str], dest_dir: Path) -> list[Path]:
    async with httpx.AsyncClient(timeout=60.0, follow_redirects=True) as client:
        async def _fetch(idx: int, url: str) -> Path:
            resp = await client.get(url)
            resp.raise_for_status()
            parsed = urlparse(url)
            name = Path(parsed.path).name or f"file_{idx}"
            out_path = dest_dir / f"{idx:02d}_{name}"
            out_path.write_bytes(resp.content)
            return out_path

        return list(await asyncio.gather(*(_fetch(idx, url) for idx, url in enumerate(urls))))


def render_file_to_image_bytes(path: Path) -> list[bytes]:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        doc = fitz.open(path)
        pages = []
        for page in doc:
            pix = page.get_pixmap(dpi=150)
            with Image.frombytes("RGB", [pix.width, pix.height], pix.samples) as img:
                buf = io.BytesIO()
                img.save(buf, format="JPEG", quality=85, optimize=True)
                pages.append(buf.getvalue())
        return pages
    with Image.open(path) as img:
        oriented = ImageOps.exif_transpose(img).convert("RGB")
        buf = io.BytesIO()
        oriented.save(buf, format="JPEG", quality=85, optimize=True)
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


def _parse_retry_delay(msg: str, default_sec: float) -> float:
    m = re.search(r"retry in (\d+(?:\.\d+)?)s", msg, re.IGNORECASE)
    if not m:
        m = re.search(r"'retryDelay':\s*'(\d+(?:\.\d+)?)s'", msg)
    if m:
        return min(max(float(m.group(1)) + 0.3, 1.0), 20.0)
    return default_sec


async def _extract_batch_with_gemini(batch: list[tuple[bytes, str, int, str, str]]) -> list[ExtractedDocument]:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=settings.gemini_api_key)
    parts = [types.Part.from_bytes(data=item[0], mime_type="image/jpeg") for item in batch]
    prompt = BATCH_EXTRACTION_PROMPT.format(count=len(batch), last_idx=len(batch) - 1)
    parts.append(prompt)

    last_exc: Exception | None = None
    for attempt in range(6):
        try:
            response = await client.aio.models.generate_content(
                model=settings.gemini_model,
                contents=parts,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.0,
                ),
            )
            items = json.loads(response.text)
            if isinstance(items, dict):
                items = [items]
            docs: list[ExtractedDocument] = []
            for idx, item in enumerate(batch):
                _, fname, pnum, sha, dh = item
                raw = items[idx] if idx < len(items) else {}
                raw["filename"] = fname
                raw["page_number"] = pnum
                raw["sha256_hash"] = sha
                raw["phash"] = dh
                docs.append(ExtractedDocument.model_validate(raw))
            return docs
        except Exception as exc:
            last_exc = exc
            msg = str(exc)
            if any(code in msg for code in ("503", "429", "UNAVAILABLE", "RESOURCE_EXHAUSTED")) and attempt < 5:
                delay = _parse_retry_delay(msg, 2.0 * (attempt + 1))
                await asyncio.sleep(delay)
                continue
            raise
    raise last_exc  # type: ignore[misc]


async def _extract_with_openai(image_bytes: bytes, filename: str, page_number: int) -> ExtractedDocument:
    from openai import AsyncOpenAI

    client = AsyncOpenAI(api_key=settings.openai_api_key)
    b64 = base64.b64encode(image_bytes).decode("ascii")
    prompt = BATCH_EXTRACTION_PROMPT.format(count=1, last_idx=0)
    resp = await client.chat.completions.create(
        model=settings.openai_model,
        temperature=0.0,
        response_format={"type": "json_object"},
        messages=[
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
                ],
            }
        ],
    )
    parsed = json.loads(resp.choices[0].message.content or "{}")
    data = parsed[0] if isinstance(parsed, list) else parsed
    data["filename"] = filename
    data["page_number"] = page_number
    return ExtractedDocument.model_validate(data)


async def extract_documents(
    file_paths: list[Path],
    save_pages_dir: Path | None = None,
) -> tuple[list[ExtractedDocument], bool]:
    """Extract structured data in batches from all unique claim pages."""
    seen_sha: set[str] = set()
    seen_dhashes: list[str] = []
    duplicate_detected = False
    unique_pages: list[tuple[bytes, str, int, str, str]] = []

    if save_pages_dir is not None:
        save_pages_dir.mkdir(parents=True, exist_ok=True)

    for path in file_paths:
        pages = render_file_to_image_bytes(path)
        for idx, img_bytes in enumerate(pages):
            page_num = idx + 1
            if save_pages_dir is not None:
                (save_pages_dir / f"{Path(path.name).name}_p{page_num}.jpg").write_bytes(img_bytes)
            sha = hashlib.sha256(img_bytes).hexdigest()
            dh = compute_dhash(img_bytes)
            if sha in seen_sha or any(hamming_distance(dh, prev) <= 4 for prev in seen_dhashes):
                duplicate_detected = True
                continue
            seen_sha.add(sha)
            seen_dhashes.append(dh)
            unique_pages.append((img_bytes, path.name, page_num, sha, dh))

    if not unique_pages:
        return [], duplicate_detected

    docs: list[ExtractedDocument] = []
    if settings.llm_provider.lower() == "openai":
        if not settings.openai_api_key:
            raise RuntimeError("OPENAI_API_KEY is not configured")
        for png_bytes, fname, pnum, sha, dh in unique_pages:
            doc = await _extract_with_openai(png_bytes, fname, pnum)
            doc.sha256_hash = sha
            doc.phash = dh
            docs.append(doc)
    else:
        if not settings.gemini_api_key:
            raise RuntimeError("GEMINI_API_KEY is not configured")
        batch_size = 8
        for i in range(0, len(unique_pages), batch_size):
            batch = unique_pages[i : i + batch_size]
            docs.extend(await _extract_batch_with_gemini(batch))

    return docs, duplicate_detected
