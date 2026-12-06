from datetime import date
from enum import Enum

from pydantic import BaseModel

from app.models.provenance import CalculatedMetric, Observation, Source


class CompanyType(str, Enum):
    LISTED = "listed"
    PRIVATE = "private"


class Company(BaseModel):
    id: str
    legal_name: str
    short_name: str
    company_type: CompanyType
    country: str
    sector: str | None = None
    nse_symbol: str | None = None
    bse_code: str | None = None
    cin: str | None = None
    brands: list[str] = []


class DealEvent(BaseModel):
    id: str
    event_date: date
    event_type: str  # announcement | completion | tranche | update
    title: str
    detail: str
    source_id: str


class Deal(BaseModel):
    id: str
    name: str
    acquirer_id: str
    target_id: str
    status: str
    announced_on: date
    summary: str
    events: list[DealEvent]


class DealView(BaseModel):
    """A deal as seen at a point in time. Nothing published after `as_of` is included."""

    deal: Deal
    as_of: date
    is_deal_date_view: bool
    acquirer: Company
    target: Company
    events: list[DealEvent]
    observations: list[Observation]
    calculated: list[CalculatedMetric]
    sources: list[Source]
    excluded_after_as_of: int
    limitations: list[str]
