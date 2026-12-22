"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ClaimSummary, fetchClaims } from "@/lib/api";

const DECISION_COLORS: Record<string, string> = {
  approve: "bg-emerald-100 text-emerald-800",
  partial: "bg-amber-100 text-amber-800",
  query: "bg-rose-100 text-rose-800",
  reject: "bg-slate-200 text-slate-800",
};

export default function QueuePage() {
  const [claims, setClaims] = useState<ClaimSummary[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetchClaims()
      .then(setClaims)
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, []);

  const totalBilled = claims.reduce((acc, c) => acc + (c.total_billed || 0), 0);
  const totalPayable = claims.reduce((acc, c) => acc + (c.payable_amount || 0), 0);
  const flaggedCount = claims.filter((c) => c.fraud_flags.length > 0).length;

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-4">
        <div className="rounded-xl border border-slate-200 bg-white p-4">
          <p className="text-xs font-medium uppercase text-slate-500">Total Claims</p>
          <p className="mt-1 text-2xl font-bold text-slate-900">{claims.length}</p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4">
          <p className="text-xs font-medium uppercase text-slate-500">Total Billed</p>
          <p className="mt-1 text-2xl font-bold text-slate-900">₹{totalBilled.toLocaleString("en-IN")}</p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4">
          <p className="text-xs font-medium uppercase text-slate-500">Total Payable</p>
          <p className="mt-1 text-2xl font-bold text-indigo-600">₹{totalPayable.toLocaleString("en-IN")}</p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4">
          <p className="text-xs font-medium uppercase text-slate-500">Fraud / Query Flagged</p>
          <p className="mt-1 text-2xl font-bold text-rose-600">{flaggedCount}</p>
        </div>
      </div>

      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white">
        <div className="border-b border-slate-200 px-5 py-3.5">
          <h1 className="text-base font-semibold text-slate-900">Claims Adjudication Queue</h1>
        </div>
        {loading ? (
          <p className="p-6 text-sm text-slate-500">Loading claims...</p>
        ) : error ? (
          <p className="p-6 text-sm text-rose-600">{error}</p>
        ) : claims.length === 0 ? (
          <p className="p-6 text-sm text-slate-500">No claims processed yet.</p>
        ) : (
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 text-xs uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">Claim ID</th>
                <th className="px-4 py-3">Policy / Plan</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">AI Decision</th>
                <th className="px-4 py-3">Payable / Billed</th>
                <th className="px-4 py-3">Fraud Flags</th>
                <th className="px-4 py-3">SOAP</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {claims.map((c) => (
                <tr key={c.claim_id} className="hover:bg-slate-50">
                  <td className="px-4 py-3 font-medium text-indigo-600">
                    <Link href={`/claims/${c.claim_id}`} className="hover:underline">
                      {c.claim_id}
                    </Link>
                  </td>
                  <td className="px-4 py-3">
                    <div className="font-medium text-slate-800">{c.policy_number}</div>
                    <div className="text-xs text-slate-500">{c.policy_type || "—"}</div>
                  </td>
                  <td className="px-4 py-3 text-xs font-medium uppercase text-slate-600">{c.status}</td>
                  <td className="px-4 py-3">
                    {c.decision ? (
                      <span
                        className={`inline-block rounded-full px-2.5 py-0.5 text-xs font-semibold uppercase ${
                          DECISION_COLORS[c.decision] || "bg-slate-100 text-slate-700"
                        }`}
                      >
                        {c.decision}
                      </span>
                    ) : (
                      "—"
                    )}
                  </td>
                  <td className="px-4 py-3">
                    <span className="font-semibold text-slate-900">
                      ₹{(c.payable_amount ?? 0).toLocaleString("en-IN")}
                    </span>{" "}
                    <span className="text-xs text-slate-400">
                      / ₹{(c.total_billed ?? 0).toLocaleString("en-IN")}
                    </span>
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex flex-wrap gap-1">
                      {c.fraud_flags.length === 0 ? (
                        <span className="text-xs text-slate-400">None</span>
                      ) : (
                        c.fraud_flags.map((f) => (
                          <span
                            key={f}
                            className="rounded bg-rose-50 px-2 py-0.5 text-xs font-medium text-rose-700"
                          >
                            {f}
                          </span>
                        ))
                      )}
                    </div>
                  </td>
                  <td className="px-4 py-3 text-xs text-slate-500">{c.soap_sync_status}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
