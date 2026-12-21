import asyncio
import tempfile
from pathlib import Path
from urllib.parse import urlparse

import httpx

from app.adjudicator import adjudicate_claim
from app.config import settings
from app.extractor import extract_documents
from app.models import ClaimResult
from app.soap_client import soap_client


async def _download_files(urls: list[str], dest_dir: Path) -> list[Path]:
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


async def process_claim_from_paths(claim_id: str, policy_number: str, file_paths: list[Path]) -> ClaimResult:
    policy_task = asyncio.create_task(soap_client.get_policy(policy_number))
    docs_task = asyncio.create_task(extract_documents(file_paths))
    policy, (docs, duplicate_files) = await asyncio.gather(policy_task, docs_task)

    result = adjudicate_claim(policy=policy, docs=docs, duplicate_files=duplicate_files)

    if settings.submit_to_core:
        await soap_client.submit_claim_decision(
            claim_id=claim_id,
            decision=result.decision,
            payable_amount=result.payable_amount,
            remarks=result.reason,
            request_id=f"{claim_id}-{policy_number}",
        )
    return result


async def process_claim_from_urls(claim_id: str, policy_number: str, urls: list[str]) -> ClaimResult:
    with tempfile.TemporaryDirectory(prefix=f"claim_{claim_id}_") as tmp:
        file_paths = await _download_files(urls, Path(tmp))
        return await process_claim_from_paths(claim_id, policy_number, file_paths)
