"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import {
  API_BASE,
  askClaimChat,
  ClaimDetailResponse,
  fetchClaimDetail,
  fetchClaims,
  reconcileClaimSoap,
  submitOfficerDecision,
} from "@/lib/api";

const DECISION_STYLES: Record<string, string> = {
  approve: "border-emerald-200 bg-emerald-50 text-emerald-950",
  partial: "border-amber-200 bg-amber-50 text-amber-950",
  query: "border-rose-200 bg-rose-50 text-rose-950",
  reject: "border-slate-300 bg-slate-100 text-slate-900",
};

export default function ClaimDetailPage() {
  const { claimId } = useParams<{ claimId: string }>();
  const [data, setData] = useState<ClaimDetailResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [selectedPageIdx, setSelectedPageIdx] = useState(0);
  const [zoomed, setZoomed] = useState(false);

  const [decision, setDecision] = useState("approve");
  const [payable, setPayable] = useState("");
  const [overrideReason, setOverrideReason] = useState("");
  const [pushSoap, setPushSoap] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saveMsg, setSaveMsg] = useState<string | null>(null);
  const [reconciling, setReconciling] = useState(false);

  const [question, setQuestion] = useState("");
  const [chatReply, setChatReply] = useState<string | null>(null);
  const [chatLoading, setChatLoading] = useState(false);
  const [neighborIds, setNeighborIds] = useState<{ prev: string | null; next: string | null }>({
    prev: null,
    next: null,
  });

  const load = async () => {
    try {
      const [res, queue] = await Promise.all([fetchClaimDetail(claimId), fetchClaims().catch(() => [])]);
      setData(res);
      setDecision(res.claim.decision || "approve");
      setPayable(String(res.claim.payable_amount ?? 0));
      const idx = queue.findIndex((c) => c.claim_id === claimId);
      if (idx >= 0) {
        setNeighborIds({
          prev: idx > 0 ? queue[idx - 1].claim_id : null,
          next: idx < queue.length - 1 ? queue[idx + 1].claim_id : null,
        });
      }
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Failed to load");
    }
  };

  useEffect(() => {
    load();
  }, [claimId]);

  const jumpToSource = (filename: string | null | undefined, pageNumber: number | undefined) => {
    if (!data || !filename) return;
    const pnum = pageNumber || 1;
    const idx = data.pages.findIndex((p) => p.filename === filename && p.page_number === pnum);
    if (idx >= 0) setSelectedPageIdx(idx);
  };

  const handleSaveDecision = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setSaveMsg(null);
    const actorId = window.localStorage.getItem("sh_copilot_officer") || "officer-1";
    try {
      const res = await submitOfficerDecision(claimId, {
        decision,
        payable_amount: Number(payable),
        override_reason: overrideReason || undefined,
        actor_id: actorId,
        push_to_soap: pushSoap,
      });
      setSaveMsg(`Saved (${res.action}) as ${actorId}`);
      setOverrideReason("");
      await load();
    } catch (err: unknown) {
      setSaveMsg(err instanceof Error ? err.message : "Save failed");
    } finally {
      setSaving(false);
    }
  };

  const handleReconcile = async () => {
    setReconciling(true);
    try {
      await reconcileClaimSoap(claimId);
      await load();
    } catch (err: unknown) {
      alert(err instanceof Error ? err.message : "Reconcile failed");
    } finally {
      setReconciling(false);
    }
  };

  const handleAsk = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!question.trim()) return;
    setChatLoading(true);
    try {
      const res = await askClaimChat(claimId, question);
      setChatReply(res.answer);
    } finally {
      setChatLoading(false);
    }
  };

  if (error) return <p className="text-sm text-rose-600">{error}</p>;
  if (!data) return <p className="text-sm text-slate-500">Loading claim {claimId}...</p>;

  const { claim, pages, line_items, audit_logs } = data;
  const activePage = pages[selectedPageIdx];
  const sources = claim.extracted_fields._sources || {};

  const headerFields = [
    { key: "patient_name", label: "Patient" },
    { key: "diagnosis", label: "Diagnosis" },
    { key: "admission_date", label: "Admission" },
    { key: "discharge_date", label: "Discharge" },
  ];

  return (
    <div className="space-y-5">
      {/* Top Breadcrumb */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <Link
            href="/"
            className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            ← Queue
          </Link>
          {neighborIds.prev && (
            <Link
              href={`/claims/${neighborIds.prev}`}
              className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-50"
            >
              ‹ Prev
            </Link>
          )}
          {neighborIds.next && (
            <Link
              href={`/claims/${neighborIds.next}`}
              className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-50"
            >
              Next ›
            </Link>
          )}
          <h1 className="text-xl font-bold text-slate-900">
            {claim.claim_id} · {String(claim.extracted_fields.patient_name || "Unknown Patient")}
          </h1>
        </div>
        <div className="flex items-center gap-2">
          <span className="rounded-full bg-slate-200 px-3 py-1 text-xs font-semibold uppercase text-slate-700">
            {claim.policy_type || "POLICY"} · {claim.policy_number}
          </span>
          <button
            type="button"
            onClick={handleReconcile}
            disabled={reconciling}
            className="rounded-lg border border-slate-300 bg-white px-3 py-1 text-xs font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50"
          >
            {reconciling ? "Reconciling..." : `SOAP: ${claim.soap_sync_status}`}
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Left Pane */}
        <div className="space-y-5 lg:col-span-7">
          {/* Adjudication Conclusion & Rationale */}
          <div
            className={`rounded-xl border p-4 shadow-sm ${
              DECISION_STYLES[claim.decision || ""] || "border-slate-200 bg-white text-slate-900"
            }`}
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-xs font-bold uppercase tracking-wider">
                Conclusion: {claim.decision || claim.status}
              </span>
              <span className="text-base font-bold">
                Payable ₹{(claim.payable_amount ?? 0).toLocaleString("en-IN")} of ₹
                {(claim.total_billed ?? 0).toLocaleString("en-IN")}
              </span>
            </div>
            <p className="mt-1.5 text-sm">{claim.reason || "No adjudication rationale recorded."}</p>
            {claim.fraud_flags.length > 0 && (
              <div className="mt-3 flex flex-wrap gap-1.5 border-t border-black/10 pt-2.5">
                {claim.fraud_flags.map((f) => (
                  <span
                    key={f}
                    className="rounded bg-rose-600 px-2.5 py-0.5 text-[11px] font-semibold uppercase text-white"
                  >
                    {f}
                  </span>
                ))}
              </div>
            )}
          </div>

          {/* Payout Math Waterfall */}
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <h2 className="mb-2.5 text-xs font-semibold uppercase tracking-wider text-slate-500">
              Payout Waterfall (Deterministic Python Math)
            </h2>
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <span className="rounded-lg bg-slate-100 px-2.5 py-1.5 font-semibold text-slate-800">
                Billed: ₹{(claim.total_billed ?? 0).toLocaleString("en-IN")}
              </span>
              <span className="text-slate-400">→</span>
              <span className="rounded-lg bg-amber-50 px-2.5 py-1.5 font-medium text-amber-800">
                Deductions / Limits: -₹
                {Math.max(0, (claim.total_billed ?? 0) - (claim.payable_amount ?? 0)).toLocaleString("en-IN")}
              </span>
              <span className="text-slate-400">→</span>
              <span className="rounded-lg bg-emerald-50 px-2.5 py-1.5 font-bold text-emerald-800 ring-1 ring-emerald-200">
                Payable: ₹{(claim.payable_amount ?? 0).toLocaleString("en-IN")}
              </span>
            </div>
          </div>

          {/* Extracted Header Fields with Source-Page Links */}
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <h2 className="mb-3 text-xs font-semibold uppercase tracking-wider text-slate-500">
              Extracted Claim Fields (click source to inspect)
            </h2>
            <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
              {headerFields.map((f) => {
                const src = sources[f.key];
                return (
                  <div key={f.key}>
                    <p className="text-xs text-slate-500">{f.label}</p>
                    <p className="font-semibold text-slate-900">
                      {String(claim.extracted_fields[f.key] || "—")}
                    </p>
                    {src && (
                      <button
                        type="button"
                        onClick={() => jumpToSource(src.file, src.page)}
                        className="mt-0.5 text-[11px] font-medium text-indigo-600 hover:underline"
                      >
                        {src.file}#p{src.page}
                      </button>
                    )}
                  </div>
                );
              })}
            </div>
          </div>

          {/* Line-Item Table */}
          <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
            <div className="border-b border-slate-200 px-4 py-3 text-sm font-semibold text-slate-900">
              Line-Item Adjudication
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 uppercase text-slate-500">
                  <tr>
                    <th className="px-3 py-2.5">Item</th>
                    <th className="px-3 py-2.5">Billed</th>
                    <th className="px-3 py-2.5">Payable</th>
                    <th className="px-3 py-2.5">Clause / Reason</th>
                    <th className="px-3 py-2.5">Source</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {line_items.map((li) => (
                    <tr key={li.id} className="hover:bg-slate-50">
                      <td className="px-3 py-2.5 font-medium text-slate-800">{li.description}</td>
                      <td className="px-3 py-2.5">₹{li.billed_amount.toLocaleString("en-IN")}</td>
                      <td className="px-3 py-2.5 font-semibold text-slate-900">
                        ₹{li.payable_amount.toLocaleString("en-IN")}
                      </td>
                      <td className="px-3 py-2.5 text-slate-600">
                        {li.policy_clause_ref ? (
                          <span className="mr-1 rounded bg-indigo-50 px-1.5 py-0.5 font-semibold text-indigo-700">
                            {li.policy_clause_ref}
                          </span>
                        ) : null}
                        {li.deduction_reason || "Payable"}
                      </td>
                      <td className="px-3 py-2.5">
                        {li.source_file ? (
                          <button
                            type="button"
                            onClick={() => jumpToSource(li.source_file, li.source_page)}
                            className="font-medium text-indigo-600 hover:underline"
                          >
                            {li.source_file}#p{li.source_page}
                          </button>
                        ) : (
                          "—"
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* Policy Citations */}
          {claim.policy_citations.length > 0 && (
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <h2 className="mb-2.5 text-sm font-semibold text-slate-900">Cited Policy Clauses</h2>
              <div className="space-y-2">
                {claim.policy_citations.map((c) => (
                  <div key={c.clause_id} className="rounded-lg border border-slate-100 bg-slate-50 p-3 text-xs">
                    <span className="font-semibold text-indigo-700">
                      Clause {c.clause_id} (p.{c.page}):
                    </span>{" "}
                    <span className="text-slate-700">{c.quote}</span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Officer Decision / Override */}
          <form onSubmit={handleSaveDecision} className="space-y-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <h2 className="text-sm font-semibold text-slate-900">Officer Decision / Override</h2>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <select
                value={decision}
                onChange={(e) => setDecision(e.target.value)}
                className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
              >
                <option value="approve">approve</option>
                <option value="partial">partial</option>
                <option value="query">query</option>
                <option value="reject">reject</option>
              </select>
              <input
                type="number"
                value={payable}
                onChange={(e) => setPayable(e.target.value)}
                placeholder="Payable INR"
                className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <input
              type="text"
              value={overrideReason}
              onChange={(e) => setOverrideReason(e.target.value)}
              placeholder="Override reason (required if changing AI decision or amount)"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <div className="flex items-center justify-between">
              <label className="flex items-center gap-2 text-xs text-slate-600">
                <input type="checkbox" checked={pushSoap} onChange={(e) => setPushSoap(e.target.checked)} />
                Push decision to SOAP Core
              </label>
              <button
                type="submit"
                disabled={saving}
                className="rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
              >
                {saving ? "Saving..." : "Confirm Decision"}
              </button>
            </div>
            {saveMsg && <p className="text-xs font-semibold text-emerald-700">{saveMsg}</p>}
          </form>

          {/* Grounded Chat */}
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <h2 className="mb-2 text-sm font-semibold text-slate-900">Ask SH-Copilot</h2>
            <form onSubmit={handleAsk} className="flex gap-2">
              <input
                type="text"
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                placeholder="Why was room rent deducted? Which clause applies?"
                className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
              <button
                type="submit"
                disabled={chatLoading}
                className="rounded-lg bg-slate-900 px-4 py-2 text-xs font-semibold text-white"
              >
                {chatLoading ? "..." : "Ask"}
              </button>
            </form>
            {chatReply && <p className="mt-3 rounded-lg bg-slate-50 p-3 text-xs leading-relaxed text-slate-800">{chatReply}</p>}
          </div>

          {/* Audit Trail */}
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <h2 className="mb-2 text-sm font-semibold text-slate-900">Audit Trail (G2)</h2>
            <ul className="space-y-1.5 text-xs text-slate-600">
              {audit_logs.map((log) => (
                <li key={log.id} className="flex justify-between border-b border-slate-100 pb-1.5">
                  <span>
                    <strong className="text-slate-900">{log.action}</strong> by {log.actor_id}
                    {log.reason ? ` — ${log.reason}` : ""}
                  </span>
                  <span className="text-slate-400">{new Date(log.timestamp).toLocaleString()}</span>
                </li>
              ))}
            </ul>
          </div>
        </div>

        {/* Right Pane: Supporting Documents */}
        <div className="lg:col-span-5">
          <div className="sticky top-20 space-y-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-slate-900">
                Supporting Documents ({pages.length})
              </h2>
              {activePage?.image_url && (
                <button
                  type="button"
                  onClick={() => setZoomed((z) => !z)}
                  className="rounded border border-slate-300 px-2 py-0.5 text-[11px] font-medium text-slate-600 hover:bg-slate-50"
                >
                  {zoomed ? "Fit" : "Zoom"}
                </button>
              )}
            </div>
            <div className="flex flex-wrap gap-1.5">
              {pages.map((p, idx) => (
                <button
                  key={p.id}
                  type="button"
                  onClick={() => setSelectedPageIdx(idx)}
                  className={`rounded-md px-2.5 py-1 text-xs font-medium transition ${
                    idx === selectedPageIdx
                      ? "bg-indigo-600 text-white shadow-sm"
                      : "bg-slate-100 text-slate-700 hover:bg-slate-200"
                  }`}
                >
                  {p.filename}#p{p.page_number} ({p.doc_type})
                </button>
              ))}
            </div>
            {activePage ? (
              <div className="space-y-3">
                {activePage.image_url && (
                  <div className="max-h-[60vh] overflow-auto rounded-lg border border-slate-200 bg-slate-100 p-2">
                    <img
                      src={`${API_BASE}${activePage.image_url}`}
                      alt={`${activePage.filename} page ${activePage.page_number}`}
                      className={zoomed ? "w-[150%] max-w-none" : "mx-auto max-h-[55vh] w-full object-contain"}
                    />
                  </div>
                )}
                <details className="rounded-lg border border-slate-200 bg-slate-50 p-2.5">
                  <summary className="cursor-pointer text-xs font-semibold text-slate-700">
                    View Extracted OCR JSON
                  </summary>
                  <pre className="mt-2 max-h-[38vh] overflow-auto rounded bg-slate-900 p-3 text-xs text-slate-100">
                    {JSON.stringify(activePage.raw_ocr_json, null, 2)}
                  </pre>
                </details>
              </div>
            ) : (
              <p className="text-xs text-slate-500">No supporting documents stored for this claim.</p>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
