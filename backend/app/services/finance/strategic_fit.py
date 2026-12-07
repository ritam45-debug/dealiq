"""Deterministic weighted strategic-fit scoring.

Pure, typed, no I/O. Takes a set of named criterion scores (each already
normalised to [0, 1] by the caller from real, caller-computed data — e.g.
how much of a mandate's sector keywords matched, how close a company's
revenue is to the mandated band) and a matching set of weights, and
returns a single weighted score on a 0-100 scale.

This function knows nothing about deals, companies or mandates — it is
the same generic "weighted sum of normalised sub-scores" used across many
scoring contexts, kept separate and testable so the screening module
(app/services/screening.py) only has to compute honest sub-scores from
real data and never invents the combination logic itself.
"""

from __future__ import annotations

_EPSILON = 1e-9


def compute_weighted_fit_score(criterion_scores: dict[str, float], weights: dict[str, float]) -> float:
    if not criterion_scores:
        raise ValueError("criterion_scores must be a non-empty dict")
    if set(criterion_scores.keys()) != set(weights.keys()):
        raise ValueError("criterion_scores and weights must have exactly the same keys")
    for name, score in criterion_scores.items():
        if not 0.0 <= score <= 1.0:
            raise ValueError(f"criterion score for {name!r} must be within [0, 1], got {score}")
    for name, w in weights.items():
        if w < 0:
            raise ValueError(f"weight for {name!r} must be non-negative")
    total_weight = sum(weights.values())
    if abs(total_weight - 1.0) > 1e-6:
        raise ValueError(f"weights must sum to 1.0, got {total_weight}")

    return sum(criterion_scores[name] * weights[name] for name in criterion_scores) * 100


def proximity_score(value: float, floor: float | None = None, ceiling: float | None = None, tolerance: float = 0.0) -> float:
    """Score how close `value` is to satisfying a [floor, ceiling] band, as a
    fraction in [0, 1]. 1.0 if value is within the band (inclusive of
    `tolerance` beyond either edge). Below `floor` or above `ceiling`, the
    score decays linearly to 0 over a distance equal to the band width (or,
    for a one-sided band, equal to the stated bound itself — e.g. missing a
    revenue floor of 500 by 500 scores 0), so it never requires a second,
    separate "how far is too far" parameter the caller would otherwise have
    to invent.

    Raises ValueError if neither floor nor ceiling is given (nothing to
    score proximity against) or if floor > ceiling.
    """
    if floor is None and ceiling is None:
        raise ValueError("at least one of floor or ceiling must be given")
    if floor is not None and ceiling is not None and floor > ceiling:
        raise ValueError("floor cannot be greater than ceiling")
    if tolerance < 0:
        raise ValueError("tolerance must be non-negative")

    if floor is not None and value < floor - tolerance:
        band_width = (ceiling - floor) if (floor is not None and ceiling is not None) else floor
        band_width = band_width if band_width > 0 else floor if floor else 1.0
        shortfall = (floor - tolerance) - value
        return max(0.0, 1.0 - shortfall / band_width) if band_width > 0 else 0.0
    if ceiling is not None and value > ceiling + tolerance:
        band_width = (ceiling - floor) if (floor is not None and ceiling is not None) else ceiling
        band_width = band_width if band_width > 0 else ceiling if ceiling else 1.0
        excess = value - (ceiling + tolerance)
        return max(0.0, 1.0 - excess / band_width) if band_width > 0 else 0.0
    return 1.0
