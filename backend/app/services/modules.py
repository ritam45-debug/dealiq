"""Single source of truth for DEALIQ modules and their build status.

The frontend navigation reads this via GET /api/v1/modules, so what the UI
says is "live" always matches what the backend actually implements.
"""

from enum import Enum

from pydantic import BaseModel


class ModuleStatus(str, Enum):
    LIVE = "live"
    FOUNDATION = "foundation"  # route + data model exist; analytics not yet built
    PLANNED = "planned"


class ModuleInfo(BaseModel):
    id: str
    number: int | None
    name: str
    route: str
    description: str
    status: ModuleStatus
    phase: int
    capabilities_live: list[str]
    capabilities_planned: list[str]


MODULES: list[ModuleInfo] = [
    ModuleInfo(id="overview", number=None, name="Overview", route="/", phase=1, status=ModuleStatus.LIVE,
               description="Deal workspace home: active case study, provenance and platform status.",
               capabilities_live=["Case-study deal view", "Point-in-time toggle", "Provenance badges", "System health"],
               capabilities_planned=["Customisable widgets"]),
    ModuleInfo(id="origination", number=1, name="Deal Origination", route="/origination", phase=2, status=ModuleStatus.FOUNDATION,
               description="Screen and rank acquisition targets from natural-language mandates.",
               capabilities_live=["Rule-based mandate parsing (revenue band, EBITDA margin, sector/brand, geography)",
                                   "Sourced screening over a 3-company FMCG snacks/bakery universe",
                                   "Deterministic weighted strategic-fit scoring (app/services/finance/strategic_fit.py) — every candidate, matched or excluded, gets a 0-100 score across only the dimensions the mandate actually specified (sector keyword overlap, geography, and revenue/margin proximity-to-band when those were mandated), equal-weighted and unit-tested against hand-calculated references; a missing observation scores 0 on that dimension rather than being silently excluded from the average"],
               capabilities_planned=["Wider company universe via NSE/BSE ingestion", "LLM-assisted mandate parsing (Phase 4)"]),
    ModuleInfo(id="intelligence", number=2, name="Company Intelligence", route="/intelligence", phase=4, status=ModuleStatus.FOUNDATION,
               description="Upload filings and reports; ask questions with page-level citations.",
               capabilities_live=["PDF upload, text extraction and page-aware chunking (POST /api/v1/documents) — deterministic, unit-tested against a real generated PDF fixture",
                                   "Document and chunk storage in Postgres (requires DATABASE_URL — see docs/ARCHITECTURE.md)",
                                   "Gemini text-embedding-004 embeddings (POST /api/v1/documents/{id}/embed) and pgvector cosine-similarity retrieval (GET /api/v1/intelligence/search) — SQL verified against a real Postgres+pgvector; live Gemini call blocked by this sandbox's egress policy, not by the code or key (see docs/ARCHITECTURE.md §5b)",
                                   "RAG Q&A with page citations (POST /api/v1/intelligence/ask, and POST /api/v1/agents/run with qa_question — LangGraph Company Intelligence agent turns retrieved chunks into a cited answer; see docs/ARCHITECTURE.md §5c, §5d)",
                                   "10-agent LangGraph orchestration skeleton (Research agent drafts a deal brief from real deal-view facts; the other 8 deal agents are honest 'not_implemented' stubs, not invented narrative)",
                                   "Company Intelligence frontend workspace (/intelligence — upload, index, ask-a-question with citations)"],
               capabilities_planned=["Segment & governance analysis"]),
    ModuleInfo(id="analysis", number=3, name="Financial Analysis", route="/analysis", phase=3, status=ModuleStatus.FOUNDATION,
               description="Deterministic ratio engine, trends, common-size statements and peer benchmarks.",
               capabilities_live=["EV/Revenue and YoY growth from stored filings",
                                   "EBITDA margin (deterministic engine, tested against hand-calculated values; live on TCPL FY2023-24)",
                                   "Full profitability/liquidity/leverage/efficiency/common-size/trend ratio engine (app/services/finance/ratios.py) — wired wherever matching balance-sheet observations exist",
                                   "Deterministic YoY and ratio-threshold anomaly detection, and a simple OLS linear-trend forecast (app/services/finance/trend_analysis.py) — unit-tested against hand-calculated reference values; runs over whatever period series/ratio bands the caller supplies (POST /api/v1/agents/run with financial_analysis_assumptions), tagged CALCULATED for the flags and ESTIMATED for the forecast; the Financial Analyst agent then narrates the real numbers it was given rather than estimating its own",
                                   "/analysis frontend tool — editable period series, YoY threshold and forecast-series inputs, anomaly table with severity, forecast card with provenance badge and agent trace",
                                   "TCPL consolidated balance sheet (FY2023-24; FY2022-23 current liabilities) — REPORTED, cross-validated across three independent secondary aggregators (Yahoo Finance, Stockopedia, Google Finance); unlocks live current ratio, quick ratio, cash ratio, debt-to-equity, debt-to-assets, net-debt/EBITDA, asset turnover and receivable days"],
               capabilities_planned=["Interest coverage, inventory/payable days and ROE/ROA/ROCE for TCPL (blocked on interest expense, COGS and net profit — not carried by the cross-validated secondary balance-sheet aggregators used for the rest of the balance sheet; see docs/ARCHITECTURE.md)", "Peer market caps for CCA, dated to the same period as the deal (current-day 2026 quotes found this phase were rejected as mismatched-vintage)"]),
    ModuleInfo(id="valuation", number=4, name="Valuation Centre", route="/valuation", phase=3, status=ModuleStatus.FOUNDATION,
               description="DCF, trading comparables and precedent transactions with sensitivities.",
               capabilities_live=["Precedent-transaction reference multiple (EV/Revenue) from the Capital Foods deal",
                                   "DCF (WACC build-up, FCFF, Gordon terminal value, sensitivity grid) and CCA/precedent engines — deterministic, unit-tested against hand-calculated values"],
               capabilities_planned=["DCF wired to an editable assumptions UI (ESTIMATED provenance)", "CCA wired to real peer market EVs (needs NSE/BSE quote ingestion)", "A multi-deal precedent set", "Football field chart"]),
    ModuleInfo(id="synergies", number=5, name="Synergy Analysis", route="/synergies", phase=5, status=ModuleStatus.FOUNDATION,
               description="Cost and revenue synergies with editable assumptions and PV.",
               capabilities_live=["Deterministic synergy present-value engine (app/services/finance/synergies.py) — unit-tested against hand-calculated reference values; computes a ramp-weighted, after-tax PV from caller-supplied assumptions (no default run-rate, ramp or discount rate is ever assumed), nets a per-year one-time integration/transition cost against the synergies with the same tax and discounting treatment, and can run several named scenarios (e.g. Conservative/Base/Aggressive) side by side in one call",
                                   "Synergy agent (POST /api/v1/agents/run with synergy_assumptions and/or synergy_scenarios) — runs the engine for real and tags the result ESTIMATED, then asks an LLM to narrate the real numbers (never recompute them); only runs if the caller supplies assumptions or scenarios, otherwise records 'not_implemented' rather than guessing",
                                   "/synergies frontend workspace — editable assumptions form with optional integration costs, per-year PV table, provenance badge and agent trace"],
               capabilities_planned=[]),
    ModuleInfo(id="risk", number=6, name="Risk Intelligence", route="/risk", phase=5, status=ModuleStatus.FOUNDATION,
               description="Transparent, evidence-linked risk scoring across nine categories.",
               capabilities_live=["Deterministic probability × impact risk-scoring engine (app/services/finance/risk_scoring.py) — unit-tested against hand-calculated reference values; computes expected loss and exposure-to-deal-value per caller-supplied risk and buckets severity (low/medium/high/critical) against fixed exposure-pct thresholds",
                                   "Risk agent (POST /api/v1/agents/run with risk_assumptions) — runs the scoring engine for real and tags it CALCULATED, then drafts a plain-language brief from the real deal view, its documented data limitations, the computed score, and any other agents' notes that ran this session; the narrative is AI_GENERATED and never recomputes or restates a different number than the engine produced",
                                   "/risk frontend workspace — editable list of named risks (probability, impact, mitigation) and deal value, expected-loss table with severity badges, risk brief, provenance badges and agent trace"],
               capabilities_planned=["Evidence links per risk", "Mitigation plan tracking"]),
    ModuleInfo(id="structuring", number=7, name="Deal Structuring", route="/structuring", phase=5, status=ModuleStatus.FOUNDATION,
               description="Sources & uses, pro forma leverage and EPS accretion/dilution.",
               capabilities_live=["Deterministic EPS accretion/dilution engine (app/services/finance/accretion_dilution.py) — unit-tested against hand-calculated reference values; standard combination-accounting pro forma EPS from caller-supplied net income, share counts, consideration mix and financing cost",
                                   "Deterministic pro forma balance sheet, ROIC and payback engines (app/services/finance/pro_forma.py) — unit-tested against hand-calculated reference values; purchase-accounting goodwill plug and combined assets/liabilities/equity, ROIC from caller-supplied NOPAT inputs and invested capital, simple payback years from cash consideration and stated incremental cash flow",
                                   "Structuring agent (POST /api/v1/agents/run with structuring_assumptions) — runs the EPS engine for real, tags the result CALCULATED (or ESTIMATED if a synergy figure was fed in, since it then inherits the least-certain input); when structuring_assumptions.pro_forma is also supplied, additionally computes goodwill/pro forma balance sheet, and ROIC/payback when their own required figures are given; only runs if the caller supplies assumptions",
                                   "/structuring frontend workspace — editable consideration/financing assumptions plus an optional pro forma balance sheet/ROIC/payback section, EPS accretion/dilution cards, provenance badge and agent trace"],
               capabilities_planned=[]),
    ModuleInfo(id="committee", number=8, name="Investment Committee", route="/committee", phase=6, status=ModuleStatus.FOUNDATION,
               description="Consolidated IC memo, recommendation and the Devil's Advocate challenge.",
               capabilities_live=["Devil's Advocate agent (part of POST /api/v1/agents/run) — critiques whatever other agents' notes actually ran this session (research/synergy/risk/structuring); if nothing ran yet, says so plainly rather than inventing a critique to react to",
                                   "Investment Committee agent (part of POST /api/v1/agents/run) — synthesizes a recommendation from whatever agent output is available, explicitly naming which agents it had and which it didn't, so the recommendation never implies a fuller analysis happened than what actually ran; every successful run unconditionally sets requires_human_review: true — there is no code path that produces a recommendation without it",
                                   "/committee frontend workspace — runs the full pipeline, shows a non-dismissible human-review banner above the recommendation whenever requires_human_review is set (with a local 'mark as reviewed' acknowledgement), and lays out the recommendation plus every agent's notes and the run trace"],
               capabilities_planned=["A persisted human-review sign-off (who reviewed it and when), rather than the current page-local acknowledgement"]),
    ModuleInfo(id="data-sources", number=None, name="Data Sources", route="/data-sources", phase=1, status=ModuleStatus.LIVE,
               description="Source registry with tiers, publication dates and provenance rules.",
               capabilities_live=["Source registry", "Source tier hierarchy",
                                   "NSE/BSE announcement adapters (parsing logic unit-tested; live calls unverified in this sandbox — see docs/ARCHITECTURE.md)"],
               capabilities_planned=["SEC EDGAR adapter", "Verification workflow", "Scheduled re-ingestion"]),
    ModuleInfo(id="settings", number=None, name="Settings", route="/settings", phase=1, status=ModuleStatus.LIVE,
               description="Theme, accent colour and display preferences.",
               capabilities_live=["Dark/light theme", "Custom accent colour", "Number format"],
               capabilities_planned=["User accounts & roles"]),
]
