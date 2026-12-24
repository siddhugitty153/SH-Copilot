"""Run SH-Copilot across all 60 claims in ../claims_index.json."""
import asyncio
import json
import os
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("DATABASE_URL", f"sqlite:///{(ROOT / 'all_60.db').as_posix()}")
sys.path.insert(0, str(ROOT / "backend"))

from app.db.session import SessionLocal, init_db  # noqa: E402
from app.workers.tasks import run_claim_pipeline  # noqa: E402


async def main() -> None:
    db_file = ROOT / "all_60.db"
    if db_file.exists():
        db_file.unlink()
    init_db()

    data_root = ROOT.parent
    index = json.loads((data_root / "claims_index.json").read_text())
    gold = {item["claim_id"]: item for item in json.loads((data_root / "gold_set_20.json").read_text())}

    rows = []
    errors = []
    db = SessionLocal()
    try:
        for entry in index:
            cid = entry["claim_id"]
            files = [data_root / "claims" / cid / f for f in entry["files"]]
            t0 = time.perf_counter()
            try:
                result = await run_claim_pipeline(cid, entry["policy_number"], files, db)
                elapsed = round(time.perf_counter() - t0, 2)
                g = gold.get(cid)
                gold_ok = (
                    (result.decision == g["decision"] and abs(result.payable_amount - g["payable_amount"]) <= 1.0)
                    if g
                    else None
                )
                row = {
                    "claim_id": cid,
                    "policy_number": entry["policy_number"],
                    "decision": result.decision,
                    "payable_amount": result.payable_amount,
                    "total_billed": result.fields.total_billed,
                    "fraud_flags": result.fraud_flags,
                    "clauses": result.policy_clauses,
                    "latency_sec": elapsed,
                    "gold_match": gold_ok,
                }
                rows.append(row)
                tag = f"GOLD={'PASS' if gold_ok else 'DIFF'}" if gold_ok is not None else "OK"
                print(
                    f"[{tag}] {cid}: {result.decision} ₹{result.payable_amount:,.0f}/₹{result.fields.total_billed:,.0f} "
                    f"flags={result.fraud_flags} ({elapsed}s)",
                    flush=True,
                )
            except Exception as exc:
                elapsed = round(time.perf_counter() - t0, 2)
                errors.append({"claim_id": cid, "error": str(exc), "latency_sec": elapsed})
                print(f"[ERR] {cid}: {exc} ({elapsed}s)", flush=True)
    finally:
        db.close()

    dec_counts = Counter(r["decision"] for r in rows)
    flag_counts = Counter(f for r in rows for f in r["fraud_flags"])
    avg_lat = round(sum(r["latency_sec"] for r in rows) / len(rows), 2) if rows else 0.0
    gold_rows = [r for r in rows if r["gold_match"] is not None]
    gold_pass = sum(1 for r in gold_rows if r["gold_match"])

    summary = {
        "total_attempted": len(index),
        "succeeded": len(rows),
        "failed": len(errors),
        "gold_20_exact": f"{gold_pass}/{len(gold_rows)}",
        "decision_distribution": dict(dec_counts),
        "fraud_flag_counts": dict(flag_counts),
        "avg_latency_sec": avg_lat,
        "errors": errors,
        "results": rows,
    }
    (ROOT / "all_60_report.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    md = [
        "# SH-Copilot 60-Claim Batch Report",
        "",
        f"- **Processed:** {len(rows)}/{len(index)} (Errors: {len(errors)})",
        f"- **Gold 20 Exact Match:** {gold_pass}/{len(gold_rows)}",
        f"- **Decisions:** {dict(dec_counts)}",
        f"- **Fraud Flags:** {dict(flag_counts)}",
        f"- **Avg Latency / Claim:** {avg_lat}s",
        "",
        "| Claim | Decision | Payable / Billed | Flags | Latency |",
        "|---|---|---|---|---|",
    ]
    for r in rows:
        md.append(
            f"| {r['claim_id']} | {r['decision']} | ₹{r['payable_amount']:,.0f} / ₹{r['total_billed']:,.0f} | "
            f"{', '.join(r['fraud_flags']) or '—'} | {r['latency_sec']}s |"
        )
    (ROOT / "all_60_report.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"\nDone: {len(rows)}/{len(index)} succeeded, Gold={gold_pass}/{len(gold_rows)}, Avg={avg_lat}s", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
