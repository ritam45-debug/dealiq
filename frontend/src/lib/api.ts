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
  fit_score: number | null; // 0-100, deterministic weighted strategic fit
  fit_score_breakdown: Record<string, number> | null;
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

// --- Agent graph (Phase 5/6: synergy, risk, structuring, Devil's Advocate, Investment Committee) ---

export interface SynergyAssumptions {
  cost_synergies_annual: number;
  revenue_synergies_annual: number;
  revenue_synergy_margin: number; // decimal 0-1
  ramp_schedule: number[]; // fraction of run-rate per year
  tax_rate: number; // decimal
  discount_rate: number; // decimal
  integration_costs?: number[] | null; // same length as ramp_schedule, 0 where none
}

export interface SynergyYearResult {
  year: number;
  ramp_fraction: number;
  pretax_synergies: number;
  after_tax_synergies: number;
  integration_cost_pretax: number;
  integration_cost_after_tax: number;
  net_after_tax: number;
  present_value: number;
}

export interface SynergyResult {
  years: SynergyYearResult[];
  total_after_tax_undiscounted: number;
  total_integration_cost_after_tax: number;
  net_after_tax_undiscounted: number;
  present_value: number;
}

export interface SynergyScenarioAssumptions {
  name: string;
  cost_synergies_annual: number;
  revenue_synergies_annual: number;
  revenue_synergy_margin: number;
  ramp_schedule: number[];
  tax_rate: number;
  discount_rate: number;
  integration_costs?: number[] | null;
}

export interface SynergyScenarioResult {
  name: string;
  result: SynergyResult;
}

export interface ProFormaAssumptions {
  acquirer_assets: number;
  acquirer_liabilities: number;
  target_assets: number;
  target_liabilities: number;
  new_equity_issued?: number;
  new_debt_raised?: number;
  combined_ebit?: number | null;
  invested_capital?: number | null;
  annual_after_tax_cash_flow?: number | null;
}

export interface StructuringAssumptions {
  acquirer_net_income: number;
  acquirer_shares_outstanding: number;
  target_net_income: number;
  cash_consideration: number;
  new_shares_issued?: number;
  financing_rate?: number; // decimal
  tax_rate: number; // decimal
  pretax_synergies_annual?: number;
  pro_forma?: ProFormaAssumptions | null;
}

export interface StructuringResult {
  standalone_eps: number;
  pro_forma_eps: number;
  accretion_dilution_pct: number;
  pro_forma_net_income: number;
  pro_forma_shares_outstanding: number;
  goodwill?: number | null;
  pro_forma_total_assets?: number | null;
  pro_forma_total_liabilities?: number | null;
  pro_forma_equity?: number | null;
  roic?: number | null;
  payback_years?: number | null;
}

export interface RiskItem {
  name: string;
  category: string;
  probability: number; // decimal 0-1
  impact_amount: number;
  mitigation?: string | null;
}

export interface RiskAssumptions {
  deal_value: number;
  items: RiskItem[];
}

export interface ScoredRisk {
  name: string;
  category: string;
  probability: number;
  impact_amount: number;
  expected_loss: number;
  exposure_pct: number;
  severity: "low" | "medium" | "high" | "critical";
  mitigation?: string | null;
}

export interface RiskScoreResult {
  risks: ScoredRisk[];
  total_expected_loss: number;
  total_exposure_pct: number;
  overall_severity: "low" | "medium" | "high" | "critical";
}

export interface MetricSeriesInput {
  metric: string;
  periods: string[];
  values: number[];
}

export interface RatioBoundInput {
  floor?: number | null;
  ceiling?: number | null;
}

export interface FinancialAnalysisAssumptions {
  yoy_series?: MetricSeriesInput[];
  yoy_threshold?: number;
  ratio_values?: Record<string, number>;
  ratio_bounds?: Record<string, RatioBoundInput>;
  forecast_metric?: string;
  forecast_values?: number[];
  forecast_periods_ahead?: number;
}

export interface AnomalyFlag {
  metric: string;
  kind: "yoy_growth" | "ratio_threshold";
  period_label: string;
  value: number;
  reference_value: number | null;
  deviation: number;
  severity: "moderate" | "severe";
}

export interface ForecastResult {
  metric: string;
  slope: number;
  intercept: number;
  r_squared: number;
  forecasted_values: number[];
}

export interface AgentTraceEntry {
  agent: string;
  status: "ok" | "not_implemented" | "error";
  started_at: string;
  finished_at: string | null;
  detail: string | null;
}

export interface AgentRunResult {
  deal_id: string;
  as_of: string;
  research_brief: string | null;
  research_provenance: ProvenanceClass | null;
  qa_answer: string | null;
  qa_provenance: ProvenanceClass | null;
  qa_citations: Citation[];
  financial_analyst_notes: string | null;
  financial_analyst_provenance: ProvenanceClass | null;
  anomaly_flags: AnomalyFlag[] | null;
  anomaly_flags_provenance: ProvenanceClass | null;
  forecast_result: ForecastResult | null;
  forecast_provenance: ProvenanceClass | null;
  valuation_notes: string | null;
  valuation_provenance: ProvenanceClass | null;
  synergy_result: SynergyResult | null;
  synergy_notes: string | null;
  synergy_provenance: ProvenanceClass | null;
  synergy_scenario_results: SynergyScenarioResult[] | null;
  synergy_scenario_provenance: ProvenanceClass | null;
  risk_score: RiskScoreResult | null;
  risk_score_provenance: ProvenanceClass | null;
  risk_notes: string | null;
  risk_provenance: ProvenanceClass | null;
  structuring_result: StructuringResult | null;
  structuring_notes: string | null;
  structuring_provenance: ProvenanceClass | null;
  devils_advocate_notes: string | null;
  devils_advocate_provenance: ProvenanceClass | null;
  investment_committee_recommendation: string | null;
  investment_committee_provenance: ProvenanceClass | null;
  requires_human_review: boolean;
  agent_trace: AgentTraceEntry[];
}

export async function runAgents(
  body: {
    deal_id: string;
    as_of?: string;
    qa_question?: string;
    financial_analysis_assumptions?: FinancialAnalysisAssumptions;
    synergy_assumptions?: SynergyAssumptions;
    synergy_scenarios?: SynergyScenarioAssumptions[];
    risk_assumptions?: RiskAssumptions;
    structuring_assumptions?: StructuringAssumptions;
  },
  signal?: AbortSignal
): Promise<AgentRunResult> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE}/api/v1/agents/run`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal,
      cache: "no-store",
    });
  } catch (e) {
    if ((e as Error).name === "AbortError") throw e;
    throw new ApiError(`Can't reach the DEALIQ API at ${API_BASE}. Start the backend (see README) and retry.`);
  }
  return handleJsonResponse<AgentRunResult>(res);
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
