"""Benchmark SH-Copilot against ../gold_set_20.json."""
import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.db.session import SessionLocal, init_db  # noqa: E402
from app.workers.tasks import run_claim_pipeline  # noqa: E402


async def main(limit: int = 20) -> None:
    init_db()
    data_root = ROOT.parent
    index = {item["claim_id"]: item for item in json.loads((data_root / "claims_index.json").read_text())}
    gold = json.loads((data_root / "gold_set_20.json").read_text())[:limit]

    decision_matches = 0
    amount_matches = 0
    db = SessionLocal()

    try:
        for expected in gold:
            cid = expected["claim_id"]
            entry = index[cid]
            files = [data_root / "claims" / cid / f for f in entry["files"]]
            result = await run_claim_pipeline(cid, entry["policy_number"], files, db)

            dec_ok = result.decision == expected["decision"]
            amt_ok = abs(result.payable_amount - expected["payable_amount"]) <= 1
            decision_matches += int(dec_ok)
            amount_matches += int(amt_ok)

            status = "PASS" if (dec_ok and amt_ok) else "DIFF"
            print(
                f"[{status}] {cid}: pred=({result.decision}, {result.payable_amount}) "
                f"gold=({expected['decision']}, {expected['payable_amount']}) flags={result.fraud_flags}",
                flush=True,
            )
    finally:
        db.close()

    print(f"\nDecision accuracy: {decision_matches}/{len(gold)}")
    print(f"Payable accuracy:  {amount_matches}/{len(gold)}")


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 20
    asyncio.run(main(n))
