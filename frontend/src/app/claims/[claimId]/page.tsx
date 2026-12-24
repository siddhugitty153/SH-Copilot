"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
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
  approve: "border-emerald-200 bg-emerald-50/80 text-emerald-950",
  partial: "border-amber-200 bg-amber-50/80 text-amber-950",
  query: "border-rose-200 bg-rose-50/80 text-rose-950",
  reject: "border-slate-300 bg-slate-100 text-slate-900",
};

const DECISION_BADGE: Record<string, string> = {
  approve: "bg-emerald-600 text-white",
  partial: "bg-amber-600 text-white",
  query: "bg-rose-600 text-white",
  reject: "bg-slate-700 text-white",
};

export default function ClaimDetailPage() {
  const { claimId } = useParams<{ claimId: string }>();
  const router = useRouter();
  const [data, setData] = useState<ClaimDetailResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [selectedPageIdx, setSelectedPageIdx] = useState(0);
  const [zoomed, setZoomed] = useState(false);

  const [decision, setDecision] = useState("approve");
  const [payable, setPayable] = useState("");
  const [networkFlag, setNetworkFlag] = useState(true);
  const [overrideReason, setOverrideReason] = useState("");
  const [pushSoap, setPushSoap] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saveMsg, setSaveMsg] = useState<string | null>(null);
  const [reconciling, setReconciling] = useState(false);

  const [chatOpen, setChatOpen] = useState(true);
  const [question, setQuestion] = useState("");
  const [chatHistory, setChatHistory] = useState<Array<{ q: string; a: string }>>([]);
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
      setNetworkFlag(res.claim.network);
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
    setSelectedPageIdx(0);
    setChatHistory([]);
    load();
  }, [claimId]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement) return;
      if (e.key === "ArrowLeft" && neighborIds.prev) router.push(`/claims/${neighborIds.prev}`);
      if (e.key === "ArrowRight" && neighborIds.next) router.push(`/claims/${neighborIds.next}`);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [neighborIds, router]);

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
        network: networkFlag,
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
    const q = question.trim();
    if (!q) return;
    setChatLoading(true);
    setQuestion("");
    try {
      const res = await askClaimChat(claimId, q);
      setChatHistory((prev) => [...prev, { q, a: res.answer }]);
    } finally {
      setChatLoading(false);
    }
  };

  if (error) return <p className="text-sm text-rose-600">{error}</p>;
  if (!data) return <p className="text-sm text-slate-500">Loading claim {claimId}...</p>;

  const { claim, pages, line_items, audit_logs } = data;
  const activePage = pages[selectedPageIdx];
  const sources = claim.extracted_fields._sources || {};
  const billed = claim.total_billed ?? 0;
  const pay = claim.payable_amount ?? 0;
  const deducted = Math.max(0, billed - pay);

  const headerFields = [
    { key: "patient_name", label: "Patient" },
    { key: "diagnosis", label: "Diagnosis" },
    { key: "admission_date", label: "Admission" },
    { key: "discharge_date", label: "Discharge" },
  ];

  return (
    <div className="space-y-5">
      {/* Top Triage Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white px-4 py-3 shadow-sm">
        <div className="flex items-center gap-2.5">
          <Link
            href="/"
            className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-100"
          >
            ← Queue
          </Link>
          <div className="flex items-center rounded-lg border border-slate-200 bg-slate-50">
            <Link
              href={neighborIds.prev ? `/claims/${neighborIds.prev}` : "#"}
              aria-disabled={!neighborIds.prev}
              className={`px-2.5 py-1.5 text-xs font-medium ${
                neighborIds.prev ? "text-slate-700 hover:bg-slate-100" : "pointer-events-none text-slate-300"
              }`}
            >
              ‹ Prev
            </Link>
            <span className="h-4 w-px bg-slate-200" />
            <Link
              href={neighborIds.next ? `/claims/${neighborIds.next}` : "#"}
              aria-disabled={!neighborIds.next}
              className={`px-2.5 py-1.5 text-xs font-medium ${
                neighborIds.next ? "text-slate-700 hover:bg-slate-100" : "pointer-events-none text-slate-300"
              }`}
            >
              Next ›
            </Link>
          </div>
          <div className="ml-1">
            <h1 className="text-lg font-bold tracking-tight text-slate-900">
              {claim.claim_id}{" "}
              <span className="font-normal text-slate-500">
                · {String(claim.extracted_fields.patient_name || "Unknown Patient")}
              </span>
            </h1>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <span className="rounded-full bg-indigo-50 px-3 py-1 text-xs font-semibold text-indigo-700 ring-1 ring-indigo-200">
            {claim.policy_type || "POLICY"} · {claim.policy_number}
          </span>
          <span className="rounded-full bg-slate-100 px-2.5 py-1 text-xs font-semibold uppercase text-slate-700 ring-1 ring-slate-200">
            {claim.claim_type || "inpatient"}
          </span>
          <span
            className={`rounded-full px-2.5 py-1 text-xs font-semibold ${
              claim.network
                ? "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200"
                : "bg-amber-50 text-amber-800 ring-1 ring-amber-200"
            }`}
          >
            {claim.network ? "Network" : "Non-Network"}
          </span>
          <button
            type="button"
            onClick={handleReconcile}
            disabled={reconciling}
            className="rounded-lg border border-slate-200 bg-white px-3 py-1 text-xs font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50"
          >
            {reconciling ? "Reconciling..." : `SOAP: ${claim.soap_sync_status}`}
          </button>
          <button
            type="button"
            onClick={() => setChatOpen((o) => !o)}
            className="rounded-lg bg-slate-900 px-3 py-1 text-xs font-semibold text-white hover:bg-slate-800"
          >
            {chatOpen ? "Hide Copilot" : "Ask Copilot"}
          </button>
        </div>
      </div>

      {/* Main Split-Screen Workspace */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Left Pane: Decision, Waterfall, Fields, Line Items, Citations, Override, Audit */}
        <div className="space-y-5 lg:col-span-7">
          {/* Adjudication Banner + Payout Waterfall */}
          <div
            className={`rounded-xl border p-4 shadow-sm ${
              DECISION_STYLES[claim.decision || ""] || "border-slate-200 bg-white text-slate-900"
            }`}
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span
                className={`rounded-md px-2.5 py-0.5 text-xs font-bold uppercase tracking-wider ${
                  DECISION_BADGE[claim.decision || ""] || "bg-slate-800 text-white"
                }`}
              >
                {claim.decision || claim.status}
              </span>
              <div className="flex items-center gap-2 text-xs">
                <span className="rounded bg-white/80 px-2 py-1 font-medium text-slate-700">
                  Billed ₹{billed.toLocaleString("en-IN")}
                </span>
                <span>→</span>
                <span className="rounded bg-white/80 px-2 py-1 font-medium text-amber-800">
                  -₹{deducted.toLocaleString("en-IN")}
                </span>
                <span>→</span>
                <span className="rounded bg-white px-2.5 py-1 font-bold text-slate-900 shadow-sm">
                  Payable ₹{pay.toLocaleString("en-IN")}
                </span>
              </div>
            </div>
            <p className="mt-2.5 text-sm leading-snug">{claim.reason || "No adjudication rationale recorded."}</p>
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

          {/* Extracted Fields */}
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                Extracted Claim Fields
              </h2>
              <span className="text-[11px] text-slate-400">Click source link to jump to page</span>
            </div>
            <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
              {headerFields.map((f) => {
                const src = sources[f.key];
                return (
                  <div key={f.key} className="rounded-lg bg-slate-50/70 p-2.5">
                    <p className="text-[11px] font-medium text-slate-500">{f.label}</p>
                    <p className="mt-0.5 text-sm font-semibold text-slate-900">
                      {String(claim.extracted_fields[f.key] || "—")}
                    </p>
                    {src && (
                      <button
                        type="button"
                        onClick={() => jumpToSource(src.file, src.page)}
                        className="mt-1 text-[11px] font-medium text-indigo-600 hover:underline"
                      >
                        ↗ {src.file}#p{src.page}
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
              Line-Item Adjudication ({line_items.length})
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 uppercase text-slate-500">
                  <tr>
                    <th className="px-3.5 py-2.5">Item</th>
                    <th className="px-3.5 py-2.5 text-right">Billed</th>
                    <th className="px-3.5 py-2.5 text-right">Payable</th>
                    <th className="px-3.5 py-2.5">Clause / Reason</th>
                    <th className="px-3.5 py-2.5">Source</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {line_items.map((li) => (
                    <tr key={li.id} className="hover:bg-slate-50">
                      <td className="px-3.5 py-2.5 font-medium text-slate-800">{li.description}</td>
                      <td className="px-3.5 py-2.5 text-right text-slate-600">
                        ₹{li.billed_amount.toLocaleString("en-IN")}
                      </td>
                      <td className="px-3.5 py-2.5 text-right font-semibold text-slate-900">
                        ₹{li.payable_amount.toLocaleString("en-IN")}
                      </td>
                      <td className="px-3.5 py-2.5 text-slate-600">
                        {li.policy_clause_ref ? (
                          <span className="mr-1.5 rounded bg-indigo-50 px-1.5 py-0.5 font-semibold text-indigo-700">
                            {li.policy_clause_ref}
                          </span>
                        ) : null}
                        {li.deduction_reason || "Payable"}
                      </td>
                      <td className="px-3.5 py-2.5">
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
              <h2 className="mb-2.5 text-xs font-semibold uppercase tracking-wider text-slate-500">
                Cited Policy Clauses
              </h2>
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
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-4">
                <label className="flex items-center gap-1.5 text-xs text-slate-600">
                  <input type="checkbox" checked={networkFlag} onChange={(e) => setNetworkFlag(e.target.checked)} />
                  Network Hospital
                </label>
                <label className="flex items-center gap-1.5 text-xs text-slate-600">
                  <input type="checkbox" checked={pushSoap} onChange={(e) => setPushSoap(e.target.checked)} />
                  Push to SOAP Core
                </label>
              </div>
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

          {/* Audit Trail */}
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <h2 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500">
              Audit Trail (G2)
            </h2>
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
                  className="rounded-md border border-slate-300 px-2.5 py-1 text-[11px] font-semibold text-slate-700 hover:bg-slate-50"
                >
                  {zoomed ? "Fit Width" : "Zoom 150%"}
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
                  {p.doc_type} · {p.filename}#p{p.page_number}
                </button>
              ))}
            </div>
            {activePage ? (
              <div className="space-y-3">
                {activePage.image_url && (
                  <div className="max-h-[65vh] overflow-auto rounded-lg border border-slate-200 bg-slate-100 p-2">
                    <img
                      src={`${API_BASE}${activePage.image_url}`}
                      alt={`${activePage.filename} page ${activePage.page_number}`}
                      className={zoomed ? "w-[150%] max-w-none" : "mx-auto max-h-[60vh] w-full object-contain"}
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

      {/* Collapsible Copilot Chat Drawer */}
      {chatOpen && (
        <div className="fixed bottom-5 right-5 z-40 w-96 rounded-2xl border border-slate-200 bg-white shadow-2xl">
          <div className="flex items-center justify-between rounded-t-2xl bg-slate-900 px-4 py-3 text-white">
            <span className="text-xs font-semibold">Ask SH-Copilot · {claim.claim_id}</span>
            <button type="button" onClick={() => setChatOpen(false)} className="text-xs text-slate-300 hover:text-white">
              ✕
            </button>
          </div>
          <div className="max-h-72 space-y-2.5 overflow-y-auto p-3 text-xs">
            {chatHistory.length === 0 ? (
              <p className="text-slate-400">Ask about deductions, clauses, or extracted line items for this claim.</p>
            ) : (
              chatHistory.map((m, i) => (
                <div key={i} className="space-y-1">
                  <div className="rounded-lg bg-indigo-50 p-2 font-medium text-indigo-900">{m.q}</div>
                  <div className="rounded-lg bg-slate-50 p-2 leading-relaxed text-slate-800">{m.a}</div>
                </div>
              ))
            )}
          </div>
          <form onSubmit={handleAsk} className="flex gap-2 border-t border-slate-200 p-3">
            <input
              type="text"
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="Ask about this claim..."
              className="flex-1 rounded-lg border border-slate-300 px-3 py-1.5 text-xs focus:border-indigo-500 focus:outline-none"
            />
            <button
              type="submit"
              disabled={chatLoading}
              className="rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white disabled:opacity-50"
            >
              {chatLoading ? "..." : "Send"}
            </button>
          </form>
        </div>
      )}
    </div>
  );
}
