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
                                   "Sourced screening over a 3-company FMCG snacks/bakery universe"],
               capabilities_planned=["Wider company universe via NSE/BSE ingestion", "LLM-assisted mandate parsing (Phase 4)", "Strategic-fit scoring beyond keyword match"]),
    ModuleInfo(id="intelligence", number=2, name="Company Intelligence", route="/intelligence", phase=4, status=ModuleStatus.PLANNED,
               description="Upload filings and reports; ask questions with page-level citations.",
               capabilities_live=[],
               capabilities_planned=["PDF parsing", "RAG Q&A with page citations", "Segment & governance analysis"]),
    ModuleInfo(id="analysis", number=3, name="Financial Analysis", route="/analysis", phase=3, status=ModuleStatus.FOUNDATION,
               description="Deterministic ratio engine, trends, common-size statements and peer benchmarks.",
               capabilities_live=["EV/Revenue and YoY growth from stored filings"],
               capabilities_planned=["Profitability, liquidity, leverage, efficiency ratios", "Common-size & horizontal analysis", "Anomaly detection", "Forecasting"]),
    ModuleInfo(id="valuation", number=4, name="Valuation Centre", route="/valuation", phase=3, status=ModuleStatus.PLANNED,
               description="DCF, trading comparables and precedent transactions with sensitivities.",
               capabilities_live=[],
               capabilities_planned=["DCF (FCFF, WACC, terminal value)", "Comparable companies", "Precedent transactions", "Football field", "WACC × g sensitivity"]),
    ModuleInfo(id="synergies", number=5, name="Synergy Analysis", route="/synergies", phase=5, status=ModuleStatus.PLANNED,
               description="Cost and revenue synergies with editable assumptions and PV.",
               capabilities_live=[],
               capabilities_planned=["Cost & revenue synergy builder", "Integration costs", "Realisation timeline", "PV of synergies"]),
    ModuleInfo(id="risk", number=6, name="Risk Intelligence", route="/risk", phase=5, status=ModuleStatus.PLANNED,
               description="Transparent, evidence-linked risk scoring across nine categories.",
               capabilities_live=[],
               capabilities_planned=["Probability × impact scoring", "Evidence links", "Mitigation plans"]),
    ModuleInfo(id="structuring", number=7, name="Deal Structuring", route="/structuring", phase=5, status=ModuleStatus.PLANNED,
               description="Sources & uses, pro forma leverage and EPS accretion/dilution.",
               capabilities_live=[],
               capabilities_planned=["Sources & uses", "Pro forma balance sheet", "EPS accretion/dilution", "ROIC & payback"]),
    ModuleInfo(id="committee", number=8, name="Investment Committee", route="/committee", phase=6, status=ModuleStatus.PLANNED,
               description="Consolidated IC memo, recommendation and the Devil's Advocate challenge.",
               capabilities_live=[],
               capabilities_planned=["IC memo", "Recommendation with evidence", "Devil's Advocate agent", "Human review checkpoints"]),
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
