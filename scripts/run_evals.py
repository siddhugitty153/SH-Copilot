"""G1 Reproducible 20-claim Gold-Set Evaluator for SH-Copilot."""
import asyncio
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("DATABASE_URL", f"sqlite:///{(ROOT / 'eval_run.db').as_posix()}")
sys.path.insert(0, str(ROOT / "backend"))

from app.db.session import SessionLocal, init_db  # noqa: E402
from app.workers.tasks import run_claim_pipeline  # noqa: E402

# Estimated Gemini 3.5 Flash-Lite cost per 5-page claim (~6k input tokens + ~800 output tokens)
ESTIMATED_COST_INR_PER_CLAIM = 0.08


def _diag_match(pred: str, gold: str) -> bool:
    p, g = pred.strip().lower(), gold.strip().lower()
    return bool(p and g and (g in p or p in g))


async def main(limit: int = 20) -> None:
    db_file = ROOT / "eval_run.db"
    if db_file.exists():
        db_file.unlink()
    init_db()

    data_root = ROOT.parent
    index = {item["claim_id"]: item for item in json.loads((data_root / "claims_index.json").read_text())}
    gold = json.loads((data_root / "gold_set_20.json").read_text())[:limit]

    rows = []
    db = SessionLocal()
    try:
        for expected in gold:
            cid = expected["claim_id"]
            entry = index[cid]
            files = [data_root / "claims" / cid / f for f in entry["files"]]
            t0 = time.perf_counter()
            result = await run_claim_pipeline(cid, entry["policy_number"], files, db)
            elapsed = round(time.perf_counter() - t0, 2)

            dec_ok = result.decision == expected["decision"]
            abs_err = abs(result.payable_amount - expected["payable_amount"])
            amt_ok = abs_err <= 1.0
            name_ok = result.fields.patient_name.strip().lower() == expected["patient_name"].strip().lower()
            adm_ok = result.fields.admission_date == expected["admission_date"]
            dis_ok = result.fields.discharge_date == expected["discharge_date"]
            diag_ok = _diag_match(result.fields.diagnosis, expected["diagnosis"])

            row = {
                "claim_id": cid,
                "pred_decision": result.decision,
                "gold_decision": expected["decision"],
                "decision_ok": dec_ok,
                "pred_payable": result.payable_amount,
                "gold_payable": expected["payable_amount"],
                "payable_ok": amt_ok,
                "abs_error": abs_err,
                "name_ok": name_ok,
                "adm_ok": adm_ok,
                "dis_ok": dis_ok,
                "diag_ok": diag_ok,
                "fraud_flags": result.fraud_flags,
                "latency_sec": elapsed,
            }
            rows.append(row)
            tag = "PASS" if (dec_ok and amt_ok) else "DIFF"
            print(
                f"[{tag}] {cid}: pred=({result.decision}, {result.payable_amount}) "
                f"gold=({expected['decision']}, {expected['payable_amount']}) "
                f"flags={result.fraud_flags} ({elapsed}s)",
                flush=True,
            )
    finally:
        db.close()

    n = len(rows)
    dec_acc = sum(r["decision_ok"] for r in rows)
    amt_acc = sum(r["payable_ok"] for r in rows)
    mae = round(sum(r["abs_error"] for r in rows) / n, 2) if n else 0.0
    avg_lat = round(sum(r["latency_sec"] for r in rows) / n, 2) if n else 0.0
    name_acc = sum(r["name_ok"] for r in rows)
    adm_acc = sum(r["adm_ok"] for r in rows)
    dis_acc = sum(r["dis_ok"] for r in rows)
    diag_acc = sum(r["diag_ok"] for r in rows)
    field_f1 = round((name_acc + adm_acc + dis_acc + diag_acc) / (4 * n), 4) if n else 0.0

    summary = {
        "total_claims": n,
        "decision_accuracy": f"{dec_acc}/{n}",
        "payable_accuracy": f"{amt_acc}/{n}",
        "payable_mae_inr": mae,
        "field_level_f1": field_f1,
        "patient_name_accuracy": f"{name_acc}/{n}",
        "admission_date_accuracy": f"{adm_acc}/{n}",
        "discharge_date_accuracy": f"{dis_acc}/{n}",
        "diagnosis_accuracy": f"{diag_acc}/{n}",
        "avg_latency_sec": avg_lat,
        "est_cost_inr_per_claim": ESTIMATED_COST_INR_PER_CLAIM,
        "results": rows,
    }
    (ROOT / "eval_report.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    md_lines = [
        "# SH-Copilot Gold-Set Evaluation Report (G1)",
        "",
        f"- **Claims Evaluated:** {n}",
        f"- **Decision Accuracy:** {dec_acc}/{n} ({dec_acc/n:.0%})",
        f"- **Payable Accuracy (±₹1):** {amt_acc}/{n} ({amt_acc/n:.0%})",
        f"- **Payable MAE:** ₹{mae}",
        f"- **Field-Level F1:** {field_f1:.2%} (Name {name_acc}/{n} | Adm {adm_acc}/{n} | Dis {dis_acc}/{n} | Diag {diag_acc}/{n})",
        f"- **Avg Latency / Claim:** {avg_lat}s",
        f"- **Est. VLM Cost / Claim:** ₹{ESTIMATED_COST_INR_PER_CLAIM:.2f}",
        "",
        "| Claim | Pred | Gold | Payable (Pred / Gold) | Flags | Latency | Status |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        st = "PASS" if (r["decision_ok"] and r["payable_ok"]) else "DIFF"
        md_lines.append(
            f"| {r['claim_id']} | {r['pred_decision']} | {r['gold_decision']} | "
            f"₹{r['pred_payable']:,.0f} / ₹{r['gold_payable']:,.0f} | "
            f"{', '.join(r['fraud_flags']) or '—'} | {r['latency_sec']}s | {st} |"
        )
    (ROOT / "eval_report.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    print(
        f"\nSaved eval_report.json and eval_report.md ({dec_acc}/{n} decision, {amt_acc}/{n} payable, "
        f"MAE=₹{mae}, F1={field_f1:.2%}, Cost=₹{ESTIMATED_COST_INR_PER_CLAIM:.2f}/claim)",
        flush=True,
    )


if __name__ == "__main__":
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else 20
    asyncio.run(main(limit))
