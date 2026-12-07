"""Deterministic probability x impact risk scoring.

Pure, typed, no I/O. Given a list of named risks (each with a stated
probability and a stated dollar impact if realised) and the deal's
consideration value, computes an expected-loss figure per risk and an
exposure-to-deal-value percentage, then buckets each into a severity band.
Severity thresholds are expressed as a fraction of deal value so they scale
sensibly across deals of very different sizes.

Raises ValueError for meaningless inputs rather than returning a number:
negative probabilities/impacts, probabilities outside [0, 1], a non-positive
deal value, or an empty risk list.
"""

from __future__ import annotations

from dataclasses import dataclass

# Exposure (expected_loss / deal_value) thresholds for severity bands.
_CRITICAL_THRESHOLD = 0.10
_HIGH_THRESHOLD = 0.05
_MEDIUM_THRESHOLD = 0.01


def _severity_for(exposure_pct: float) -> str:
    if exposure_pct >= _CRITICAL_THRESHOLD:
        return "critical"
    if exposure_pct >= _HIGH_THRESHOLD:
        return "high"
    if exposure_pct >= _MEDIUM_THRESHOLD:
        return "medium"
    return "low"


@dataclass(frozen=True)
class RiskItemInput:
    name: str
    category: str
    probability: float  # 0..1
    impact_amount: float  # currency, same unit/currency as deal_value
    mitigation: str | None = None


@dataclass(frozen=True)
class ScoredRisk:
    name: str
    category: str
    probability: float
    impact_amount: float
    expected_loss: float
    exposure_pct: float  # expected_loss / deal_value
    severity: str  # "low" | "medium" | "high" | "critical"
    mitigation: str | None


@dataclass(frozen=True)
class RiskScoringResult:
    risks: list[ScoredRisk]  # sorted by expected_loss, descending
    total_expected_loss: float
    total_exposure_pct: float
    overall_severity: str


def compute_risk_score(risks: list[RiskItemInput], deal_value: float) -> RiskScoringResult:
    if deal_value <= 0:
        raise ValueError("deal_value must be positive")
    if not risks:
        raise ValueError("risks must be a non-empty list")

    scored: list[ScoredRisk] = []
    for r in risks:
        if not r.name or not r.name.strip():
            raise ValueError("each risk must have a non-empty name")
        if not (0.0 <= r.probability <= 1.0):
            raise ValueError(f"probability for risk {r.name!r} must be within [0, 1]")
        if r.impact_amount < 0:
            raise ValueError(f"impact_amount for risk {r.name!r} must be non-negative")

        expected_loss = r.probability * r.impact_amount
        exposure_pct = expected_loss / deal_value
        scored.append(
            ScoredRisk(
                name=r.name,
                category=r.category,
                probability=r.probability,
                impact_amount=r.impact_amount,
                expected_loss=expected_loss,
                exposure_pct=exposure_pct,
                severity=_severity_for(exposure_pct),
                mitigation=r.mitigation,
            )
        )

    scored.sort(key=lambda s: s.expected_loss, reverse=True)
    total_expected_loss = sum(s.expected_loss for s in scored)
    total_exposure_pct = total_expected_loss / deal_value

    return RiskScoringResult(
        risks=scored,
        total_expected_loss=total_expected_loss,
        total_exposure_pct=total_exposure_pct,
        overall_severity=_severity_for(total_exposure_pct),
    )
