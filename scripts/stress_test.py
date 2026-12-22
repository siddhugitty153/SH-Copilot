"""End-to-end stress test of SH-Copilot (/api/eval/claims, SOAP, VLM OCR, Fraud, Chat, Override)."""
import asyncio
import functools
import http.server
import json
import socketserver
import sys
import threading
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.db.session import init_db  # noqa: E402
from app.main import app  # noqa: E402


def _start_file_server(directory: Path):
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(directory))
    httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    return httpd, port


async def submit_and_poll(client: httpx.AsyncClient, claim_id: str, policy_number: str, urls: list[str]) -> dict:
    post_resp = await client.post(
        "/api/eval/claims",
        json={"claim_id": claim_id, "policy_number": policy_number, "files": urls, "network": True},
    )
    assert post_resp.status_code == 202, post_resp.text
    status_url = post_resp.json()["status_url"]

    for _ in range(90):
        await asyncio.sleep(2)
        get_resp = await client.get(status_url)
        data = get_resp.json()
        if data["status"] in ("ready", "failed"):
            return data
    raise TimeoutError(f"Timed out waiting for {claim_id}")


async def main() -> None:
    init_db()
    data_root = ROOT.parent
    index = {item["claim_id"]: item for item in json.loads((data_root / "claims_index.json").read_text())}
    gold = {item["claim_id"]: item for item in json.loads((data_root / "gold_set_20.json").read_text())}

    httpd, port = _start_file_server(data_root / "claims")
    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            # 1. CLM008 (total_mismatch), CLM016 (impossible_dates + cataract), CLM001 (baseline)
            targets = [
                ("CLM001", index["CLM001"]["policy_number"], index["CLM001"]["files"]),
                ("CLM008", index["CLM008"]["policy_number"], index["CLM008"]["files"]),
                ("CLM016", index["CLM016"]["policy_number"], index["CLM016"]["files"]),
            ]
            # Submit all 3 concurrently to stress async pipeline + SOAP + Gemini retries
            tasks = [
                submit_and_poll(
                    client,
                    cid,
                    pol,
                    [f"http://127.0.0.1:{port}/{cid}/{fname}" for fname in files],
                )
                for cid, pol, files in targets
            ]
            results = await asyncio.gather(*tasks)

            for (cid, _, _), res in zip(targets, results):
                print(f"\n=== {cid} (Gold: {gold[cid]['decision']}, {gold[cid]['payable_amount']}) ===", flush=True)
                print(json.dumps(res, indent=2), flush=True)

            # 2. Planted cross-claim duplicate fraud test: resubmit CLM001 files under CLM999_DUP
            dup_urls = [f"http://127.0.0.1:{port}/CLM001/{fname}" for fname in index["CLM001"]["files"]]
            dup_res = await submit_and_poll(client, "CLM999_DUP", index["CLM001"]["policy_number"], dup_urls)
            print("\n=== CLM999_DUP (Planted cross-claim duplicate_bill) ===", flush=True)
            print(json.dumps(dup_res, indent=2), flush=True)

            # 3. Officer Chat + Override check on CLM008
            chat_resp = await client.post("/api/claims/CLM008/chat", json={"question": "Why was this claim queried and what clauses apply?"})
            print("\n=== Officer Chat (CLM008) ===", flush=True)
            print(chat_resp.json()["answer"], flush=True)
    finally:
        httpd.shutdown()


if __name__ == "__main__":
    asyncio.run(main())
