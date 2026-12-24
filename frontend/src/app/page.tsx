"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { ClaimSummary, fetchClaims, uploadClaimFiles } from "@/lib/api";

const DECISION_BADGES: Record<string, string> = {
  approve: "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200",
  partial: "bg-amber-50 text-amber-700 ring-1 ring-amber-200",
  query: "bg-rose-50 text-rose-700 ring-1 ring-rose-200",
  reject: "bg-slate-100 text-slate-700 ring-1 ring-slate-300",
};

export default function QueuePage() {
  const [claims, setClaims] = useState<ClaimSummary[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [filterDecision, setFilterDecision] = useState<string>("all");
  const [filterPlan, setFilterPlan] = useState<string>("all");
  const [filterFraud, setFilterFraud] = useState<string>("all");

  const [showUpload, setShowUpload] = useState(false);
  const [upClaimId, setUpClaimId] = useState("");
  const [upPolicy, setUpPolicy] = useState("STH2400074");
  const [upFiles, setUpFiles] = useState<FileList | null>(null);
  const [uploading, setUploading] = useState(false);

  const load = () => {
    fetchClaims()
      .then(setClaims)
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, []);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return claims.filter((c) => {
      if (filterDecision !== "all" && c.decision !== filterDecision) return false;
      if (filterPlan !== "all" && (c.policy_type || "").toUpperCase() !== filterPlan) return false;
      if (filterFraud === "flagged" && c.fraud_flags.length === 0) return false;
      if (filterFraud === "clean" && c.fraud_flags.length > 0) return false;
      if (
        filterFraud !== "all" &&
        filterFraud !== "flagged" &&
        filterFraud !== "clean" &&
        !c.fraud_flags.includes(filterFraud)
      ) {
        return false;
      }
      if (!q) return true;
      return (
        c.claim_id.toLowerCase().includes(q) ||
        c.policy_number.toLowerCase().includes(q) ||
        (c.patient_name || "").toLowerCase().includes(q) ||
        (c.diagnosis || "").toLowerCase().includes(q) ||
        String(c.payable_amount ?? "").includes(q) ||
        String(c.total_billed ?? "").includes(q)
      );
    });
  }, [claims, search, filterDecision, filterPlan, filterFraud]);

  const totalBilled = claims.reduce((acc, c) => acc + (c.total_billed || 0), 0);
  const totalPayable = claims.reduce((acc, c) => acc + (c.payable_amount || 0), 0);
  const flaggedCount = claims.filter((c) => c.fraud_flags.length > 0).length;
  const turnarounds = claims.map((c) => c.turnaround_sec).filter((v): v is number => v !== null);
  const avgTurnaround = turnarounds.length
    ? (turnarounds.reduce((a, b) => a + b, 0) / turnarounds.length).toFixed(1)
    : "—";

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!upClaimId.trim() || !upPolicy.trim() || !upFiles || upFiles.length === 0) return;
    setUploading(true);
    try {
      const fd = new FormData();
      fd.append("claim_id", upClaimId.trim());
      fd.append("policy_number", upPolicy.trim());
      fd.append("network", "true");
      Array.from(upFiles).forEach((f) => fd.append("files", f));
      await uploadClaimFiles(fd);
      setShowUpload(false);
      setUpClaimId("");
      setUpFiles(null);
      setTimeout(load, 1000);
    } catch (err: unknown) {
      alert(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setUploading(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Claims Queue</h1>
          <p className="text-sm text-slate-500">
            Review AI-adjudicated claims, verify supporting documents, and push decisions to SOAP Core.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={load}
            className="rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            Refresh
          </button>
          <button
            type="button"
            onClick={() => setShowUpload(true)}
            className="rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white shadow-sm hover:bg-indigo-700"
          >
            + Upload Claim
          </button>
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-4">
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <p className="text-xs font-medium uppercase tracking-wider text-slate-500">Total Claims</p>
          <p className="mt-1.5 text-2xl font-bold text-slate-900">{claims.length}</p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <p className="text-xs font-medium uppercase tracking-wider text-slate-500">Payable / Billed</p>
          <p className="mt-1.5 text-2xl font-bold text-indigo-600">
            ₹{totalPayable.toLocaleString("en-IN")}
            <span className="ml-1 text-xs font-normal text-slate-400">
              / ₹{totalBilled.toLocaleString("en-IN")}
            </span>
          </p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <p className="text-xs font-medium uppercase tracking-wider text-slate-500">Fraud / Query Flagged</p>
          <p className="mt-1.5 text-2xl font-bold text-rose-600">{flaggedCount}</p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <p className="text-xs font-medium uppercase tracking-wider text-slate-500">Avg AI Turnaround</p>
          <p className="mt-1.5 text-2xl font-bold text-emerald-600">
            {avgTurnaround === "—" ? "—" : `${avgTurnaround}s`}
          </p>
        </div>
      </div>

      {/* Filters */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white p-3 shadow-sm">
        <div className="flex flex-wrap items-center gap-1.5">
          {["all", "approve", "partial", "query", "reject"].map((d) => (
            <button
              key={d}
              type="button"
              onClick={() => setFilterDecision(d)}
              className={`rounded-lg px-3 py-1.5 text-xs font-semibold uppercase transition ${
                filterDecision === d
                  ? "bg-slate-900 text-white"
                  : "bg-slate-100 text-slate-600 hover:bg-slate-200"
              }`}
            >
              {d}
            </button>
          ))}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select
            value={filterPlan}
            onChange={(e) => setFilterPlan(e.target.value)}
            className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 focus:border-indigo-500 focus:outline-none"
          >
            <option value="all">All Plans</option>
            <option value="SMART">SMART</option>
            <option value="FAMILY">FAMILY</option>
            <option value="SENIOR">SENIOR</option>
          </select>
          <select
            value={filterFraud}
            onChange={(e) => setFilterFraud(e.target.value)}
            className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 focus:border-indigo-500 focus:outline-none"
          >
            <option value="all">All Fraud Signals</option>
            <option value="flagged">Any Fraud Flag</option>
            <option value="clean">Clean Only</option>
            <option value="duplicate_bill">duplicate_bill</option>
            <option value="total_mismatch">total_mismatch</option>
            <option value="impossible_dates">impossible_dates</option>
            <option value="name_age_mismatch">name_age_mismatch</option>
          </select>
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search name, diagnosis, ID, policy, amount..."
            className="w-64 rounded-lg border border-slate-300 px-3 py-1.5 text-xs focus:border-indigo-500 focus:outline-none"
          />
          {(filterDecision !== "all" || filterPlan !== "all" || filterFraud !== "all" || search) && (
            <button
              type="button"
              onClick={() => {
                setFilterDecision("all");
                setFilterPlan("all");
                setFilterFraud("all");
                setSearch("");
              }}
              className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-100"
            >
              Reset ({filtered.length}/{claims.length})
            </button>
          )}
        </div>
      </div>

      {/* Claims Table */}
      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
        {loading ? (
          <p className="p-8 text-center text-sm text-slate-500">Loading claims...</p>
        ) : error ? (
          <p className="p-8 text-center text-sm text-rose-600">{error}</p>
        ) : filtered.length === 0 ? (
          <p className="p-8 text-center text-sm text-slate-500">No matching claims found.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 bg-slate-50 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-4 py-3">Claim</th>
                  <th className="px-4 py-3">Policy / Plan</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Decision</th>
                  <th className="px-4 py-3">Payable / Billed</th>
                  <th className="px-4 py-3">Fraud Signals</th>
                  <th className="px-4 py-3">TAT</th>
                  <th className="px-4 py-3">SOAP</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filtered.map((c) => (
                  <tr key={c.claim_id} className="transition hover:bg-indigo-50/40">
                    <td className="px-4 py-3.5">
                      <Link href={`/claims/${c.claim_id}`} className="font-semibold text-indigo-600 hover:underline">
                        {c.claim_id}
                      </Link>
                      {(c.patient_name || c.diagnosis) && (
                        <div className="text-xs text-slate-500">
                          {c.patient_name || "—"}
                          {c.diagnosis ? ` · ${c.diagnosis}` : ""}
                        </div>
                      )}
                    </td>
                    <td className="px-4 py-3.5">
                      <div className="font-medium text-slate-800">{c.policy_number}</div>
                      <div className="text-xs text-slate-500">
                        {c.policy_type || "—"} · {c.claim_type || "inpatient"} · {c.network ? "Network" : "Non-Net"}
                      </div>
                    </td>
                    <td className="px-4 py-3.5 text-xs font-medium uppercase text-slate-600">{c.status}</td>
                    <td className="px-4 py-3.5">
                      {c.decision ? (
                        <span
                          className={`inline-block rounded-full px-2.5 py-0.5 text-[11px] font-semibold uppercase ${
                            DECISION_BADGES[c.decision] || "bg-slate-100 text-slate-700"
                          }`}
                        >
                          {c.decision}
                        </span>
                      ) : (
                        "—"
                      )}
                    </td>
                    <td className="px-4 py-3.5">
                      <span className="font-semibold text-slate-900">
                        ₹{(c.payable_amount ?? 0).toLocaleString("en-IN")}
                      </span>
                      <span className="ml-1 text-xs text-slate-400">
                        / ₹{(c.total_billed ?? 0).toLocaleString("en-IN")}
                      </span>
                    </td>
                    <td className="px-4 py-3.5">
                      <div className="flex flex-wrap gap-1">
                        {c.fraud_flags.length === 0 ? (
                          <span className="text-xs text-slate-400">Clean</span>
                        ) : (
                          c.fraud_flags.map((f) => (
                            <span
                              key={f}
                              className="rounded bg-rose-50 px-2 py-0.5 text-[11px] font-medium text-rose-700 ring-1 ring-rose-200"
                            >
                              {f}
                            </span>
                          ))
                        )}
                      </div>
                    </td>
                    <td className="px-4 py-3.5 text-xs text-slate-500">
                      {c.turnaround_sec !== null ? `${c.turnaround_sec}s` : "—"}
                    </td>
                    <td className="px-4 py-3.5 text-xs text-slate-500">{c.soap_sync_status}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Upload Modal */}
      {showUpload && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <form
            onSubmit={handleUpload}
            className="w-full max-w-md space-y-4 rounded-2xl bg-white p-6 shadow-xl"
          >
            <div className="flex items-center justify-between">
              <h2 className="text-base font-bold text-slate-900">Upload Multi-File Claim</h2>
              <button
                type="button"
                onClick={() => setShowUpload(false)}
                className="text-xs text-slate-500 hover:text-slate-800"
              >
                Close
              </button>
            </div>
            <div className="space-y-3 text-sm">
              <input
                required
                value={upClaimId}
                onChange={(e) => setUpClaimId(e.target.value)}
                placeholder="Claim ID (e.g. CLM021)"
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
              <input
                required
                value={upPolicy}
                onChange={(e) => setUpPolicy(e.target.value)}
                placeholder="Policy Number (e.g. STH2400074)"
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
              <input
                required
                type="file"
                multiple
                accept=".pdf,.jpg,.jpeg,.png,.webp"
                onChange={(e) => setUpFiles(e.target.files)}
                className="w-full text-xs text-slate-600"
              />
            </div>
            <button
              type="submit"
              disabled={uploading}
              className="w-full rounded-lg bg-indigo-600 py-2 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
            >
              {uploading ? "Uploading & Queuing..." : "Submit Claim"}
            </button>
          </form>
        </div>
      )}
    </div>
  );
}
