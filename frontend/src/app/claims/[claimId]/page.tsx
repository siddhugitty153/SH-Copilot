"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { API_BASE, askClaimChat, ClaimDetailResponse, fetchClaimDetail, submitOfficerDecision } from "@/lib/api";

const DECISION_STYLES: Record<string, string> = {
  approve: "border-emerald-200 bg-emerald-50 text-emerald-900",
  partial: "border-amber-200 bg-amber-50 text-amber-900",
  query: "border-rose-200 bg-rose-50 text-rose-900",
  reject: "border-slate-300 bg-slate-100 text-slate-900",
};

export default function ClaimDetailPage() {
  const { claimId } = useParams<{ claimId: string }>();
  const [data, setData] = useState<ClaimDetailResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [selectedPageIdx, setSelectedPageIdx] = useState(0);

  const [decision, setDecision] = useState("approve");
  const [payable, setPayable] = useState("");
  const [overrideReason, setOverrideReason] = useState("");
  const [pushSoap, setPushSoap] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saveMsg, setSaveMsg] = useState<string | null>(null);

  const [question, setQuestion] = useState("");
  const [chatReply, setChatReply] = useState<string | null>(null);
  const [chatLoading, setChatLoading] = useState(false);

  const load = async () => {
    try {
      const res = await fetchClaimDetail(claimId);
      setData(res);
      setDecision(res.claim.decision || "approve");
      setPayable(String(res.claim.payable_amount ?? 0));
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Failed to load");
    }
  };

  useEffect(() => {
    load();
  }, [claimId]);

  const jumpToSource = (filename: string | null, pageNumber: number) => {
    if (!data) return;
    const idx = data.pages.findIndex((p) => p.filename === filename && p.page_number === pageNumber);
    if (idx >= 0) setSelectedPageIdx(idx);
  };

  const handleSaveDecision = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setSaveMsg(null);
    try {
      const res = await submitOfficerDecision(claimId, {
        decision,
        payable_amount: Number(payable),
        override_reason: overrideReason || undefined,
        push_to_soap: pushSoap,
      });
      setSaveMsg(`Saved (${res.action})`);
      setOverrideReason("");
      await load();
    } catch (err: unknown) {
      setSaveMsg(err instanceof Error ? err.message : "Save failed");
    } finally {
      setSaving(false);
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

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <Link href="/" className="text-sm text-indigo-600 hover:underline">
            ← Queue
          </Link>
          <h1 className="text-xl font-bold text-slate-900">
            {claim.claim_id} · {String(claim.extracted_fields.patient_name || "Unknown Patient")}
          </h1>
        </div>
        <span className="rounded-full bg-slate-200 px-3 py-1 text-xs font-semibold uppercase text-slate-700">
          {claim.policy_type || "POLICY"} · {claim.policy_number}
        </span>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Left Pane: Adjudication Rationale, Line Items, Citations, Override, Audit, Chat */}
        <div className="space-y-5 lg:col-span-7">
          <div
            className={`rounded-xl border p-4 ${
              DECISION_STYLES[claim.decision || ""] || "border-slate-200 bg-white text-slate-900"
            }`}
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-xs font-bold uppercase tracking-wide">
                Adjudication Conclusion: {claim.decision || claim.status}
              </span>
              <span className="text-sm font-bold">
                Payable ₹{(claim.payable_amount ?? 0).toLocaleString("en-IN")} of ₹
                {(claim.total_billed ?? 0).toLocaleString("en-IN")}
              </span>
            </div>
            <p className="mt-1.5 text-sm">{claim.reason || "No adjudication rationale recorded."}</p>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-4">
            <div className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
              <div>
                <p className="text-xs text-slate-500">Diagnosis</p>
                <p className="font-medium">{String(claim.extracted_fields.diagnosis || "—")}</p>
              </div>
              <div>
                <p className="text-xs text-slate-500">Admission</p>
                <p className="font-medium">{String(claim.extracted_fields.admission_date || "—")}</p>
              </div>
              <div>
                <p className="text-xs text-slate-500">Discharge</p>
                <p className="font-medium">{String(claim.extracted_fields.discharge_date || "—")}</p>
              </div>
              <div>
                <p className="text-xs text-slate-500">Payable / Billed</p>
                <p className="font-bold text-indigo-600">
                  ₹{(claim.payable_amount ?? 0).toLocaleString("en-IN")} / ₹
                  {(claim.total_billed ?? 0).toLocaleString("en-IN")}
                </p>
              </div>
            </div>
            {claim.fraud_flags.length > 0 && (
              <div className="mt-3 flex flex-wrap gap-1.5 border-t border-slate-100 pt-3">
                {claim.fraud_flags.map((f) => (
                  <span key={f} className="rounded bg-rose-100 px-2.5 py-0.5 text-xs font-semibold text-rose-800">
                    FLAG: {f}
                  </span>
                ))}
              </div>
            )}
          </div>

          <div className="overflow-hidden rounded-xl border border-slate-200 bg-white">
            <div className="border-b border-slate-200 px-4 py-2.5 text-sm font-semibold">
              Line-Item Adjudication (click source to jump)
            </div>
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 uppercase text-slate-500">
                <tr>
                  <th className="px-3 py-2">Item</th>
                  <th className="px-3 py-2">Billed</th>
                  <th className="px-3 py-2">Payable</th>
                  <th className="px-3 py-2">Clause / Reason</th>
                  <th className="px-3 py-2">Source</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {line_items.map((li) => (
                  <tr key={li.id}>
                    <td className="px-3 py-2 font-medium text-slate-800">{li.description}</td>
                    <td className="px-3 py-2">₹{li.billed_amount.toLocaleString("en-IN")}</td>
                    <td className="px-3 py-2 font-semibold text-slate-900">
                      ₹{li.payable_amount.toLocaleString("en-IN")}
                    </td>
                    <td className="px-3 py-2 text-slate-600">
                      {li.policy_clause_ref ? `[${li.policy_clause_ref}] ` : ""}
                      {li.deduction_reason || "Payable"}
                    </td>
                    <td className="px-3 py-2">
                      {li.source_file ? (
                        <button
                          type="button"
                          onClick={() => jumpToSource(li.source_file, li.source_page)}
                          className="text-indigo-600 hover:underline"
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

          {claim.policy_citations.length > 0 && (
            <div className="rounded-xl border border-slate-200 bg-white p-4">
              <h2 className="mb-2 text-sm font-semibold">Policy Citations</h2>
              <div className="space-y-2">
                {claim.policy_citations.map((c) => (
                  <div key={c.clause_id} className="rounded-lg bg-slate-50 p-2.5 text-xs">
                    <span className="font-semibold text-indigo-700">
                      Clause {c.clause_id} (p.{c.page}):
                    </span>{" "}
                    <span className="text-slate-700">{c.quote}</span>
                  </div>
                ))}
              </div>
            </div>
          )}

          <form onSubmit={handleSaveDecision} className="space-y-3 rounded-xl border border-slate-200 bg-white p-4">
            <h2 className="text-sm font-semibold">Officer Decision / Override</h2>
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
                className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
              >
                {saving ? "Saving..." : "Confirm Decision"}
              </button>
            </div>
            {saveMsg && <p className="text-xs font-medium text-slate-700">{saveMsg}</p>}
          </form>

          <div className="rounded-xl border border-slate-200 bg-white p-4">
            <h2 className="mb-2 text-sm font-semibold">Ask SH-Copilot (Grounded Claim Chat)</h2>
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
                className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white"
              >
                {chatLoading ? "..." : "Ask"}
              </button>
            </form>
            {chatReply && <p className="mt-3 rounded-lg bg-slate-50 p-3 text-xs text-slate-800">{chatReply}</p>}
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-4">
            <h2 className="mb-2 text-sm font-semibold">Audit Trail</h2>
            <ul className="space-y-1.5 text-xs text-slate-600">
              {audit_logs.map((log) => (
                <li key={log.id} className="flex justify-between border-b border-slate-100 pb-1">
                  <span>
                    <strong>{log.action}</strong> by {log.actor_id}
                    {log.reason ? ` — ${log.reason}` : ""}
                  </span>
                  <span className="text-slate-400">{new Date(log.timestamp).toLocaleString()}</span>
                </li>
              ))}
            </ul>
          </div>
        </div>

        {/* Right Pane: Supporting Document Viewer + Extracted OCR JSON */}
        <div className="lg:col-span-5">
          <div className="sticky top-4 space-y-3 rounded-xl border border-slate-200 bg-white p-4">
            <h2 className="text-sm font-semibold">Supporting Documents ({pages.length} pages)</h2>
            <div className="flex flex-wrap gap-1.5">
              {pages.map((p, idx) => (
                <button
                  key={p.id}
                  type="button"
                  onClick={() => setSelectedPageIdx(idx)}
                  className={`rounded-md px-2.5 py-1 text-xs font-medium ${
                    idx === selectedPageIdx
                      ? "bg-indigo-600 text-white"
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
                  <div className="overflow-hidden rounded-lg border border-slate-200 bg-slate-50">
                    <img
                      src={`${API_BASE}${activePage.image_url}`}
                      alt={`${activePage.filename} page ${activePage.page_number}`}
                      className="max-h-[55vh] w-full object-contain"
                    />
                  </div>
                )}
                <details className="rounded-lg border border-slate-200 bg-slate-50 p-2">
                  <summary className="cursor-pointer text-xs font-medium text-slate-700">
                    View Extracted OCR JSON
                  </summary>
                  <pre className="mt-2 max-h-[40vh] overflow-auto rounded bg-slate-900 p-3 text-xs text-slate-100">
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
