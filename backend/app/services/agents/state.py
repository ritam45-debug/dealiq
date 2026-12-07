"""Shared, typed state threaded through the LangGraph deal-analysis graph.

Every agent reads and writes this one Pydantic model — agents exchange
structured JSON only (docs/ARCHITECTURE.md §5), never free-form side
channels. Any text an agent produces is narrative/explanation; it is
written here as AI_GENERATED and never substitutes for a stored observation
or a deterministic calculation elsewhere in the app.
"""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, Field

# The 10 agents, in the order they run in the skeleton graph (graph.py).
# "Company Intelligence" sits right after Research because it answers
# document-grounded questions that Research may need; the rest follows the
# pipeline in docs/ARCHITECTURE.md's diagram, with Devil's Advocate critiquing
# Structuring's output before Investment Committee decides.
AGENT_NAMES: list[str] = [
    "origination",
    "research",
    "company_intelligence",
    "financial_analyst",
    "valuation",
    "synergy",
    "risk",
    "structuring",
    "devils_advocate",
    "investment_committee",
]


class AgentRunRecord(BaseModel):
    """One row of what will persist to the `agent_runs` table (§4). Kept
    here as the in-memory trace during a graph run; the API layer is
    responsible for actually writing it to Postgres."""

    agent: str
    status: str  # "ok" | "not_implemented" | "error"
    started_at: datetime
    finished_at: datetime | None = None
    detail: str | None = None  # error message, or a one-line note for "not_implemented"


class Citation(BaseModel):
    """A single page-grounded citation backing an agent's answer — always
    traceable to a real document/page, never a page number the LLM guessed."""

    document_id: str
    file_name: str
    page_number: int
    similarity: float


class SynergyAssumptions(BaseModel):
    """Inputs to the Synergy agent's PV calculation (app/services/finance/synergies.py).
    Every field is a named assumption the caller must supply — the agent
    never invents a run-rate, ramp or discount rate itself, which is why the
    result is tagged ESTIMATED rather than CALCULATED (CALCULATED is reserved
    for a result built entirely from stored, sourced observations)."""

    cost_synergies_annual: float
    revenue_synergies_annual: float
    revenue_synergy_margin: float  # decimal, 0-1
    ramp_schedule: list[float]  # fraction of run-rate realised in each year
    tax_rate: float  # decimal
    discount_rate: float  # decimal
    # One-time integration/transition cash outflow per year, same length as
    # ramp_schedule (0 for a year with no spend). Gets the same tax shield
    # and discounting as the synergies, netted against them year by year.
    integration_costs: list[float] | None = None


class SynergyYearResult(BaseModel):
    year: int
    ramp_fraction: float
    pretax_synergies: float
    after_tax_synergies: float
    integration_cost_pretax: float = 0.0
    integration_cost_after_tax: float = 0.0
    net_after_tax: float
    present_value: float


class SynergyResult(BaseModel):
    years: list[SynergyYearResult]
    total_after_tax_undiscounted: float
    total_integration_cost_after_tax: float = 0.0
    net_after_tax_undiscounted: float
    present_value: float


class SynergyScenarioAssumptions(BaseModel):
    """One named scenario's full input set, for comparing several synergy
    cases (e.g. Conservative/Base/Aggressive) in a single agent run."""

    name: str
    cost_synergies_annual: float
    revenue_synergies_annual: float
    revenue_synergy_margin: float
    ramp_schedule: list[float]
    tax_rate: float
    discount_rate: float
    integration_costs: list[float] | None = None


class SynergyScenarioResult(BaseModel):
    name: str
    result: SynergyResult


class RiskItem(BaseModel):
    """One caller-supplied risk the Risk agent should score deterministically
    (app/services/finance/risk_scoring.py) rather than estimate in prose."""

    name: str
    category: str
    probability: float  # decimal, 0-1
    impact_amount: float  # currency, same unit as deal_value
    mitigation: str | None = None


class RiskAssumptions(BaseModel):
    """Inputs to the Risk agent's expected-loss scoring. The deal's
    consideration value is required so exposure can be expressed as a
    percentage of deal size, which is what makes the severity bands
    meaningful across deals of very different scale."""

    deal_value: float
    items: list[RiskItem]


class ScoredRiskResult(BaseModel):
    name: str
    category: str
    probability: float
    impact_amount: float
    expected_loss: float
    exposure_pct: float
    severity: str
    mitigation: str | None = None


class RiskScoreResult(BaseModel):
    risks: list[ScoredRiskResult]
    total_expected_loss: float
    total_exposure_pct: float
    overall_severity: str


class ProFormaAssumptions(BaseModel):
    """Optional add-on inputs for the pro forma balance sheet / ROIC /
    payback calculations (app/services/finance/pro_forma.py). Entirely
    separate from the EPS accretion/dilution inputs above — supplying
    these computes additional StructuringResult fields; omitting them
    leaves those fields None rather than estimated.

    combined_ebit + invested_capital together unlock ROIC; neither alone
    does (ROIC needs both a numerator and a denominator, and the node
    never invents one to pair with a caller-supplied other). invested_capital
    is a direct, required figure here rather than something the node
    derives from the balance sheet — an explicit choice so "invested
    capital" is always exactly what the caller meant it to be, not a
    GAAP-debatable formula hidden inside the agent.
    annual_after_tax_cash_flow unlocks payback (paired with the outer
    StructuringAssumptions.cash_consideration as the investment recouped).
    """

    acquirer_assets: float
    acquirer_liabilities: float
    target_assets: float
    target_liabilities: float
    new_equity_issued: float = 0.0
    new_debt_raised: float = 0.0
    combined_ebit: float | None = None
    invested_capital: float | None = None
    annual_after_tax_cash_flow: float | None = None


class StructuringAssumptions(BaseModel):
    """Inputs to the Structuring agent's EPS accretion/dilution calculation
    (app/services/finance/accretion_dilution.py). Same discipline as
    SynergyAssumptions: every figure must be supplied, nothing is assumed."""

    acquirer_net_income: float
    acquirer_shares_outstanding: float
    target_net_income: float
    cash_consideration: float
    new_shares_issued: float = 0.0
    financing_rate: float = 0.0  # decimal
    tax_rate: float  # decimal
    pretax_synergies_annual: float = 0.0
    pro_forma: ProFormaAssumptions | None = None


class StructuringResult(BaseModel):
    standalone_eps: float
    pro_forma_eps: float
    accretion_dilution_pct: float
    pro_forma_net_income: float
    pro_forma_shares_outstanding: float
    # Set only when StructuringAssumptions.pro_forma was supplied.
    goodwill: float | None = None
    pro_forma_total_assets: float | None = None
    pro_forma_total_liabilities: float | None = None
    pro_forma_equity: float | None = None
    # Set only when pro_forma.combined_ebit + pro_forma.invested_capital were both supplied.
    roic: float | None = None
    # Set only when pro_forma.annual_after_tax_cash_flow was supplied.
    payback_years: float | None = None


class MetricSeriesInput(BaseModel):
    """One metric's chronological history for YoY anomaly detection
    (app/services/finance/trend_analysis.py). `periods` and `values` must be
    the same length, oldest period first."""

    metric: str
    periods: list[str]
    values: list[float]


class RatioBoundInput(BaseModel):
    """An acceptable band for one ratio; at least one of floor/ceiling must
    be given."""

    floor: float | None = None
    ceiling: float | None = None


class FinancialAnalysisAssumptions(BaseModel):
    """Optional caller-supplied time series and ratio bands for the
    Financial Analyst agent's deterministic anomaly detection and
    linear-trend forecasting (app/services/finance/trend_analysis.py). Every
    field is independently optional: supplying `yoy_series` alone runs only
    YoY anomaly detection, supplying `forecast_metric`/`forecast_periods_ahead`
    alone runs only a forecast, and so on. Nothing here is invented from the
    deal's stored observations — these are the analyst's own stated figures,
    exactly like SynergyAssumptions/RiskAssumptions/StructuringAssumptions."""

    yoy_series: list[MetricSeriesInput] | None = None
    yoy_threshold: float = 0.30
    ratio_values: dict[str, float] | None = None
    ratio_bounds: dict[str, RatioBoundInput] | None = None
    forecast_metric: str | None = None
    forecast_values: list[float] | None = None
    forecast_periods_ahead: int = 1


class AnomalyFlagResult(BaseModel):
    metric: str
    kind: str  # "yoy_growth" | "ratio_threshold"
    period_label: str
    value: float
    reference_value: float | None
    deviation: float
    severity: str  # "moderate" | "severe"


class ForecastResultOutput(BaseModel):
    metric: str
    slope: float
    intercept: float
    r_squared: float
    forecasted_values: list[float]


class DealContext(BaseModel):
    """The graph's shared state. Every field an agent hasn't run yet is left
    at its default (None / empty list) rather than populated with a guess —
    an untouched field is how a caller tells "this agent hasn't run" apart
    from "this agent ran and found nothing"."""

    deal_id: str
    as_of: date

    # Research agent output
    research_brief: str | None = None
    research_provenance: str | None = None  # always "AI_GENERATED" once research_brief is set

    # Company Intelligence (RAG Q&A) — only runs if qa_question is set on input
    qa_question: str | None = None
    qa_answer: str | None = None
    qa_citations: list[Citation] = Field(default_factory=list)
    qa_provenance: str | None = None

    # Financial Analyst / Valuation agents — narrate the deterministic
    # CalculatedMetric list build_deal_view() already produces; never
    # recompute anything themselves (see graph.py).
    financial_analyst_notes: str | None = None
    financial_analyst_provenance: str | None = None  # "AI_GENERATED"
    valuation_notes: str | None = None
    valuation_provenance: str | None = None  # "AI_GENERATED"

    # Financial Analyst's deterministic add-ons — only computed when
    # financial_analysis_assumptions is given; otherwise left None.
    financial_analysis_assumptions: FinancialAnalysisAssumptions | None = None
    anomaly_flags: list[AnomalyFlagResult] | None = None
    anomaly_flags_provenance: str | None = None  # "CALCULATED" once anomaly_flags is set
    forecast_result: ForecastResultOutput | None = None
    forecast_provenance: str | None = None  # "ESTIMATED" once forecast_result is set

    # Synergy agent — only computes a number if synergy_assumptions is given
    # on input; otherwise records "not_implemented" rather than guessing one.
    synergy_assumptions: SynergyAssumptions | None = None
    synergy_result: SynergyResult | None = None
    synergy_notes: str | None = None
    synergy_provenance: str | None = None  # "ESTIMATED" once synergy_result is set
    # Optional multi-scenario comparison, independent of synergy_assumptions above —
    # both can be supplied in the same run; neither is required by the other.
    synergy_scenarios: list[SynergyScenarioAssumptions] | None = None
    synergy_scenario_results: list[SynergyScenarioResult] | None = None
    synergy_scenario_provenance: str | None = None  # "ESTIMATED" once synergy_scenario_results is set

    # Risk agent — narrative grounded in deal-view facts/limitations, plus a
    # deterministic expected-loss score when risk_assumptions is supplied.
    # Scoring is CALCULATED (pure arithmetic on caller-supplied figures); the
    # narrative that discusses it stays AI_GENERATED.
    risk_assumptions: RiskAssumptions | None = None
    risk_score: RiskScoreResult | None = None
    risk_score_provenance: str | None = None  # "CALCULATED" once risk_score is set
    risk_notes: str | None = None
    risk_provenance: str | None = None  # "AI_GENERATED" once risk_notes is set

    # Structuring agent — only computes a number if structuring_assumptions
    # is given on input; otherwise records "not_implemented".
    structuring_assumptions: StructuringAssumptions | None = None
    structuring_result: StructuringResult | None = None
    structuring_notes: str | None = None
    structuring_provenance: str | None = None  # "CALCULATED" or "ESTIMATED" (if synergies fed in)

    # Devil's Advocate — critiques whatever of the above actually ran; never
    # sees investment_committee_recommendation (it doesn't exist yet at this
    # point in the graph — see graph.py's node ordering).
    devils_advocate_notes: str | None = None
    devils_advocate_provenance: str | None = None  # "AI_GENERATED"

    # Investment Committee — synthesizes everything above into a
    # recommendation; always says plainly which agents' output it had.
    investment_committee_recommendation: str | None = None
    investment_committee_provenance: str | None = None  # "AI_GENERATED"
    # Always True once a recommendation exists — an AI_GENERATED recommendation
    # is never treated as a final decision; see docs/ARCHITECTURE.md §5 ("Human
    # review checkpoints after Valuation and before the final Committee
    # recommendation").
    requires_human_review: bool = False

    agent_trace: list[AgentRunRecord] = Field(default_factory=list)
