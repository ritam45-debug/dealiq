"""Deal Origination: natural-language mandate parsing + sourced screening.

Phase 2 scope: the parser is deterministic rule-based extraction (regex over
the mandate text), not an LLM — the AI agent layer lands in Phase 4. Every
number on a ScreeningCandidate still carries full provenance, exactly like
the rest of the platform; a company absent a figure needed by the mandate is
excluded with a stated reason rather than silently guessed at.
"""

from pydantic import BaseModel, Field

from app.models.deal import Company
from app.models.provenance import Observation, Source


class MandateCriteria(BaseModel):
    """What was understood from the mandate text."""

    raw_text: str
    revenue_min_crore: float | None = None
    revenue_max_crore: float | None = None
    ebitda_margin_min_percent: float | None = None
    require_positive_profitability: bool = False
    sector_keywords: list[str] = Field(default_factory=list)
    geography_keywords: list[str] = Field(default_factory=list)


class ScreeningCandidate(BaseModel):
    company: Company
    matched: bool
    reasons: list[str]
    observations: list[Observation]
    sources: list[Source]
    # Deterministic weighted strategic-fit score (0-100), computed from the
    # same real data used for the pass/fail filters above — a continuous
    # measure of fit rather than a hard yes/no, so an excluded company can
    # still be ranked by how close it came. See
    # app/services/finance/strategic_fit.py: compute_weighted_fit_score().
    # None only if nothing about the mandate could be scored at all (which
    # cannot currently happen — sector and geography are always scored).
    fit_score: float | None = None
    fit_score_breakdown: dict[str, float] | None = None


class ScreeningResult(BaseModel):
    criteria: MandateCriteria
    universe_size: int
    matched: list[ScreeningCandidate]
    excluded: list[ScreeningCandidate]
    universe_notes: list[str]
