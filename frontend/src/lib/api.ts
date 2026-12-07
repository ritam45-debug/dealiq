// Typed client for the DEALIQ FastAPI backend. Types mirror backend Pydantic models.

export const API_BASE = (process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000").replace(/\/$/, "");

export type ProvenanceClass = "VERIFIED" | "REPORTED" | "CALCULATED" | "ESTIMATED" | "AI_GENERATED";
export type ModuleStatus = "live" | "foundation" | "planned";

export interface Source {
  id: string;
  title: string;
  publisher: string;
  url: string;
  tier: 1 | 2 | 3 | 4;
  published_on: string;
  retrieved_on: string;
  notes: string | null;
}

export interface Observation {
  id: string;
  company_id: string;
  metric: string;
  label: string;
  value: number;
  currency: string | null;
  unit: string;
  period: string;
  period_end: string | null;
  basis: string;
  provenance: ProvenanceClass;
  source_id: string;
  source_page: number | null;
  published_on: string;
  verification: "analyst_confirmed" | "auto_extracted" | "unverified";
  note: string | null;
}

export interface CalculatedMetric {
  metric: string;
  label: string;
  value: number;
  unit: string;
  provenance: "CALCULATED";
  formula: string;
  inputs: string[];
  as_of: string;
  note: string | null;
}

export interface Company {
  id: string;
  legal_name: string;
  short_name: string;
  company_type: "listed" | "private";
  country: string;
  sector: string | null;
  nse_symbol: string | null;
  bse_code: string | null;
  cin: string | null;
  brands: string[];
}

export interface DealEvent {
  id: string;
  event_date: string;
  event_type: "announcement" | "completion" | "tranche" | "update";
  title: string;
  detail: string;
  source_id: string;
}

export interface Deal {
  id: string;
  name: string;
  acquirer_id: string;
  target_id: string;
  status: string;
  announced_on: string;
  summary: string;
  events: DealEvent[];
}

export interface DealView {
  deal: Deal;
  as_of: string;
  is_deal_date_view: boolean;
  acquirer: Company;
  target: Company;
  events: DealEvent[];
  observations: Observation[];
  calculated: CalculatedMetric[];
  sources: Source[];
  excluded_after_as_of: number;
  limitations: string[];
}

export interface DealSummary {
  id: string;
  name: string;
  announced_on: string;
  status: string;
  acquirer: string;
  target: string;
}

export interface ModuleInfo {
  id: string;
  number: number | null;
  name: string;
  route: string;
  description: string;
  status: ModuleStatus;
  phase: number;
  capabilities_live: string[];
  capabilities_planned: string[];
}

export interface Health {
  status: string;
  version: string;
  environment: string;
  components: {
    api: string;
    database: { status: "not_configured" | "connected" | "error"; detail?: string; public_tables?: number };
    llm: "configured" | "not_configured";
    data_store: { status: string; backend: "postgres" | "seed_json"; deals: number; observations: number; sources: number };
  };
}

export interface MandateCriteria {
  raw_text: string;
  revenue_min_crore: number | null;
  revenue_max_crore: number | null;
  ebitda_margin_min_percent: number | null;
  require_positive_profitability: boolean;
  sector_keywords: string[];
  geography_keywords: string[];
}

export interface ScreeningCandidate {
  company: Company;
  matched: boolean;
  reasons: string[];
  observations: Observation[];
  sources: Source[];
}

export interface ScreeningResult {
  criteria: MandateCriteria;
  universe_size: number;
  matched: ScreeningCandidate[];
  excluded: ScreeningCandidate[];
  universe_notes: string[];
}

export interface OriginationUniverse {
  companies: Company[];
  notes: string[];
}

export async function screenMandate(mandate: string, signal?: AbortSignal): Promise<ScreeningResult> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE}/api/v1/origination/screen`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mandate }),
      signal,
      cache: "no-store",
    });
  } catch (e) {
    if ((e as Error).name === "AbortError") throw e;
    throw new ApiError(`Can't reach the DEALIQ API at ${API_BASE}. Start the backend (see README) and retry.`);
  }
  if (!res.ok) {
    let detail = res.statusText;
    try {
      detail = (await res.json()).detail ?? detail;
    } catch {}
    throw new ApiError(typeof detail === "string" ? detail : `Request failed (${res.status})`, res.status);
  }
  return res.json() as Promise<ScreeningResult>;
}

export class ApiError extends Error {
  constructor(message: string, public status?: number) {
    super(message);
  }
}

// --- Company Intelligence (Phase 4) ---

export interface DocumentSummary {
  id: string;
  company_id: string | null;
  deal_id: string | null;
  file_name: string;
  page_count: number;
  parse_status: string;
  uploaded_at: string;
}

export interface UploadDocumentResult {
  document_id: string;
  file_name: string;
  page_count: number;
  chunk_count: number;
  parse_status: string;
  sha256: string;
}

export interface Citation {
  document_id: string;
  file_name: string;
  page_number: number;
  similarity: number;
}

export interface IntelligenceAskResult {
  question: string;
  answer: string | null;
  provenance: ProvenanceClass | null;
  citations: Citation[];
}

async function handleJsonResponse<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let detail = res.statusText;
    try {
      detail = (await res.json()).detail ?? detail;
    } catch {}
    throw new ApiError(typeof detail === "string" ? detail : `Request failed (${res.status})`, res.status);
  }
  return res.json() as Promise<T>;
}

export async function uploadDocument(file: File, opts?: { companyId?: string; dealId?: string }): Promise<UploadDocumentResult> {
  const form = new FormData();
  form.append("file", file);
  if (opts?.companyId) form.append("company_id", opts.companyId);
  if (opts?.dealId) form.append("deal_id", opts.dealId);
  let res: Response;
  try {
    res = await fetch(`${API_BASE}/api/v1/documents`, { method: "POST", body: form });
  } catch {
    throw new ApiError(`Can't reach the DEALIQ API at ${API_BASE}. Start the backend (see README) and retry.`);
  }
  return handleJsonResponse<UploadDocumentResult>(res);
}

export async function embedDocument(documentId: string): Promise<{ document_id: string; chunks_embedded: number; chunks_already_embedded: number }> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE}/api/v1/documents/${documentId}/embed`, { method: "POST" });
  } catch {
    throw new ApiError(`Can't reach the DEALIQ API at ${API_BASE}. Start the backend (see README) and retry.`);
  }
  return handleJsonResponse(res);
}

export async function askIntelligence(question: string, signal?: AbortSignal): Promise<IntelligenceAskResult> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE}/api/v1/intelligence/ask`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question }),
      signal,
      cache: "no-store",
    });
  } catch (e) {
    if ((e as Error).name === "AbortError") throw e;
    throw new ApiError(`Can't reach the DEALIQ API at ${API_BASE}. Start the backend (see README) and retry.`);
  }
  return handleJsonResponse<IntelligenceAskResult>(res);
}

export async function api<T>(path: string, signal?: AbortSignal): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}`, { signal, cache: "no-store" });
  } catch (e) {
    if ((e as Error).name === "AbortError") throw e;
    throw new ApiError(`Can't reach the DEALIQ API at ${API_BASE}. Start the backend (see README) and retry.`);
  }
  if (!res.ok) {
    let detail = res.statusText;
    try {
      detail = (await res.json()).detail ?? detail;
    } catch {}
    throw new ApiError(typeof detail === "string" ? detail : `Request failed (${res.status})`, res.status);
  }
  return res.json() as Promise<T>;
}
