"""Provenance models: every number DEALIQ shows carries one of these.

Provenance classes (mirrors the UI badges):
- VERIFIED      directly reported in an official source (source tier 1 or 2)
- REPORTED      reported by a reliable third party / secondary source (tier 3–4);
                shown as a fact, but not yet confirmed against an official filing
- CALCULATED    computed by a deterministic DEALIQ function from stored inputs
- ESTIMATED     produced from documented, user-editable assumptions
- AI_GENERATED  an interpretation or recommendation written by an LLM agent
"""

from datetime import date
from enum import Enum, IntEnum

from pydantic import BaseModel, Field, HttpUrl, model_validator


class ProvenanceClass(str, Enum):
    VERIFIED = "VERIFIED"
    REPORTED = "REPORTED"
    CALCULATED = "CALCULATED"
    ESTIMATED = "ESTIMATED"
    AI_GENERATED = "AI_GENERATED"


class SourceTier(IntEnum):
    REGULATORY_FILING = 1
    COMPANY_DISCLOSURE = 2
    FINANCIAL_DATABASE = 3
    SECONDARY = 4


class VerificationStatus(str, Enum):
    ANALYST_CONFIRMED = "analyst_confirmed"   # a person checked the figure against the source page
    AUTO_EXTRACTED = "auto_extracted"         # extracted by tooling; awaiting manual check
    UNVERIFIED = "unverified"


class ReportingBasis(str, Enum):
    CONSOLIDATED = "consolidated"
    STANDALONE = "standalone"
    TRANSACTION = "transaction"   # deal terms, not a period financial statement
    NOT_STATED = "not_stated"     # source does not say standalone vs consolidated
    NOT_APPLICABLE = "not_applicable"


class Source(BaseModel):
    id: str
    title: str
    publisher: str
    url: HttpUrl
    tier: SourceTier
    published_on: date
    retrieved_on: date
    notes: str | None = None


class Observation(BaseModel):
    """A single stored financial fact, e.g. Capital Foods FY2022-23 revenue."""

    id: str
    company_id: str
    metric: str = Field(description="Machine code, e.g. revenue_from_operations")
    label: str
    value: float
    currency: str | None = Field(default="INR", description="ISO 4217; None for ratios/percentages")
    unit: str = Field(description="crore | million | percent | ratio | shares | count")
    period: str = Field(description="e.g. FY2022-23, or a date for point events")
    period_end: date | None = None
    basis: ReportingBasis
    provenance: ProvenanceClass
    source_id: str
    source_page: int | None = None
    published_on: date = Field(description="When the information became public — drives point-in-time filtering")
    verification: VerificationStatus = VerificationStatus.UNVERIFIED
    note: str | None = None


class CalculatedMetric(BaseModel):
    """A metric computed by a deterministic function, with its full lineage."""

    metric: str
    label: str
    value: float
    unit: str
    provenance: ProvenanceClass = ProvenanceClass.CALCULATED
    formula: str
    inputs: list[str] = Field(description="Observation IDs used")
    as_of: date
    note: str | None = None

    @model_validator(mode="after")
    def _must_be_calculated(self):
        if self.provenance is not ProvenanceClass.CALCULATED:
            raise ValueError("CalculatedMetric must carry CALCULATED provenance")
        return self
