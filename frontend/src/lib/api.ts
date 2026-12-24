export const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export const PILOT_OFFICERS = [
  { id: "officer-1", name: "Priya Nair (Smart)" },
  { id: "officer-2", name: "Arjun Mehta (Smart)" },
  { id: "officer-3", name: "Sneha Iyer (Family)" },
  { id: "officer-4", name: "Vikram Rao (Family)" },
  { id: "officer-5", name: "Kavita Das (Senior)" },
];

export interface ClaimSummary {
  claim_id: string;
  policy_number: string;
  policy_type: string | null;
  claim_type?: string;
  patient_name?: string;
  diagnosis?: string;
  network: boolean;
  status: string;
  progress_pct: number;
  decision: string | null;
  payable_amount: number | null;
  total_billed: number | null;
  fraud_flags: string[];
  soap_sync_status: string;
  turnaround_sec: number | null;
  created_at: string;
  completed_at: string | null;
}

export interface FieldSource {
  file: string;
  page: number;
}

export interface ClaimDetailResponse {
  claim: {
    claim_id: string;
    policy_number: string;
    policy_type: string | null;
    claim_type?: string;
    network: boolean;
    status: string;
    decision: string | null;
    payable_amount: number | null;
    total_billed: number | null;
    extracted_fields: Record<string, unknown> & {
      _sources?: Record<string, FieldSource>;
    };
    fraud_flags: string[];
    policy_citations: Array<{ clause_id: string; page: number; quote: string }>;
    reason: string | null;
    soap_sync_status: string;
    soap_idempotency_key: string | null;
  };
  pages: Array<{
    id: number;
    filename: string;
    page_number: number;
    doc_type: string;
    image_url?: string;
    raw_ocr_json: Record<string, unknown>;
  }>;
  line_items: Array<{
    id: number;
    description: string;
    category: string;
    billed_amount: number;
    payable_amount: number;
    deduction_reason: string | null;
    policy_clause_ref: string | null;
    source_file: string | null;
    source_page: number;
  }>;
  audit_logs: Array<{
    id: number;
    actor_type: string;
    actor_id: string;
    action: string;
    previous_state: Record<string, unknown> | null;
    new_state: Record<string, unknown> | null;
    reason: string | null;
    timestamp: string;
  }>;
}

export async function fetchClaims(): Promise<ClaimSummary[]> {
  const res = await fetch(`${API_BASE}/api/claims`, { cache: "no-store" });
  if (!res.ok) throw new Error(`Failed to load claims (${res.status})`);
  return res.json();
}

export async function fetchClaimDetail(claimId: string): Promise<ClaimDetailResponse> {
  const res = await fetch(`${API_BASE}/api/claims/${encodeURIComponent(claimId)}`, { cache: "no-store" });
  if (!res.ok) throw new Error(`Failed to load claim ${claimId} (${res.status})`);
  return res.json();
}

export async function submitOfficerDecision(
  claimId: string,
  payload: {
    decision: string;
    payable_amount: number;
    override_reason?: string;
    actor_id?: string;
    network?: boolean;
    push_to_soap?: boolean;
  }
) {
  const res = await fetch(`${API_BASE}/api/claims/${encodeURIComponent(claimId)}/decision`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Decision failed (${res.status})`);
  }
  return res.json();
}

export async function reconcileClaimSoap(claimId: string) {
  const res = await fetch(`${API_BASE}/api/claims/${encodeURIComponent(claimId)}/reconcile`, {
    method: "POST",
  });
  if (!res.ok) throw new Error(`Reconcile failed (${res.status})`);
  return res.json();
}

export async function uploadClaimFiles(formData: FormData) {
  const res = await fetch(`${API_BASE}/api/claims/upload`, {
    method: "POST",
    body: formData,
  });
  if (!res.ok) throw new Error(`Upload failed (${res.status})`);
  return res.json();
}

export async function askClaimChat(claimId: string, question: string): Promise<{ answer: string }> {
  const res = await fetch(`${API_BASE}/api/claims/${encodeURIComponent(claimId)}/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question }),
  });
  if (!res.ok) throw new Error(`Chat failed (${res.status})`);
  return res.json();
}
