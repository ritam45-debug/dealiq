"""Deterministic anomaly detection and trend forecasting over a stated time
series of financial figures.

Pure functions: no I/O, no LLM, no stored state. Like the rest of
app/services/finance/, every function raises ValueError on inputs that would
produce a meaningless result (too few data points, a non-positive prior-period
base, mismatched lengths) rather than guessing. Forecasts are a simple
linear-trend extrapolation of caller-supplied history — never a market
prediction and never dressed up as more than arithmetic on the numbers given.
Callers (the Financial Analyst agent / API layer) are responsible for
attaching provenance: anomaly flags are CALCULATED (pure arithmetic on real
observations); a forecasted value is ESTIMATED (it is a projection, not an
observed fact).
"""

from __future__ import annotations

from dataclasses import dataclass, field


# --------------------------------------------------------------------------
# YoY / ratio-threshold anomaly detection
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class AnomalyFlag:
    """One flagged deviation: either a period-over-period swing in a metric's
    own history, or a point-in-time ratio sitting outside a stated band."""

    metric: str
    kind: str  # "yoy_growth" | "ratio_threshold"
    period_label: str
    value: float
    reference_value: float | None  # prior-period value for yoy_growth; the breached bound for ratio_threshold
    deviation: float  # growth fraction for yoy_growth; signed distance from the bound for ratio_threshold
    severity: str  # "moderate" | "severe"


@dataclass(frozen=True)
class MetricSeries:
    """One metric's chronological history: `periods[i]` is the label (e.g. a
    fiscal year) for `values[i]`. Must be given oldest-first."""

    metric: str
    periods: list[str]
    values: list[float]


def _severity_for(abs_deviation: float, threshold: float) -> str:
    # Severe once the deviation is at least double the threshold itself —
    # a plain, explainable rule rather than a fitted/opaque one.
    return "severe" if abs_deviation >= 2 * threshold else "moderate"


def detect_yoy_anomalies(series: list[MetricSeries], threshold: float = 0.30) -> list[AnomalyFlag]:
    """Flag period-over-period growth whose absolute value exceeds `threshold`
    (0.30 = 30%) for any metric in `series`.

    Each MetricSeries needs at least 2 periods (one comparison). A
    non-positive prior-period value makes growth undefined, so that
    comparison is skipped rather than raising — one bad period in a long
    series shouldn't kill every other comparison in it. If `series` is empty,
    or every series has fewer than 2 periods, raises ValueError: there is
    nothing to compare.
    """
    if not series:
        raise ValueError("series cannot be empty")
    if threshold <= 0:
        raise ValueError("threshold must be positive")

    flags: list[AnomalyFlag] = []
    any_comparable = False
    for s in series:
        if len(s.periods) != len(s.values):
            raise ValueError(f"metric '{s.metric}': periods and values must be the same length")
        if len(s.values) < 2:
            continue
        any_comparable = True
        for i in range(1, len(s.values)):
            prior = s.values[i - 1]
            if prior <= 0:
                continue  # growth undefined from a zero/negative base — not flaggable, not an error
            growth = s.values[i] / prior - 1.0
            if abs(growth) > threshold:
                flags.append(
                    AnomalyFlag(
                        metric=s.metric,
                        kind="yoy_growth",
                        period_label=s.periods[i],
                        value=s.values[i],
                        reference_value=prior,
                        deviation=growth,
                        severity=_severity_for(abs(growth), threshold),
                    )
                )
    if not any_comparable:
        raise ValueError("every series has fewer than 2 periods — nothing to compare")
    return flags


@dataclass(frozen=True)
class RatioBound:
    """An acceptable band for a ratio. At least one of floor/ceiling must be
    given; omit the one that doesn't apply (e.g. only a ceiling for leverage)."""

    floor: float | None = None
    ceiling: float | None = None


def detect_ratio_threshold_anomalies(
    ratios: dict[str, float], bounds: dict[str, RatioBound], period_label: str = "current"
) -> list[AnomalyFlag]:
    """Flag any ratio in `ratios` that falls outside its stated band in
    `bounds`. Ratios with no matching entry in `bounds` are ignored (no band
    stated, nothing to flag against). Raises ValueError if `ratios` is empty,
    or if any bound names neither floor nor ceiling.
    """
    if not ratios:
        raise ValueError("ratios cannot be empty")
    for name, b in bounds.items():
        if b.floor is None and b.ceiling is None:
            raise ValueError(f"bound for '{name}' must set at least one of floor/ceiling")
        if b.floor is not None and b.ceiling is not None and b.floor > b.ceiling:
            raise ValueError(f"bound for '{name}': floor cannot exceed ceiling")

    flags: list[AnomalyFlag] = []
    for name, value in ratios.items():
        bound = bounds.get(name)
        if bound is None:
            continue
        if bound.floor is not None and value < bound.floor:
            deviation = value - bound.floor
            span = bound.floor if bound.ceiling is None else max(bound.ceiling - bound.floor, 1e-9)
            flags.append(
                AnomalyFlag(
                    metric=name,
                    kind="ratio_threshold",
                    period_label=period_label,
                    value=value,
                    reference_value=bound.floor,
                    deviation=deviation,
                    severity=_severity_for(abs(deviation), span if span > 0 else abs(deviation) or 1.0),
                )
            )
        elif bound.ceiling is not None and value > bound.ceiling:
            deviation = value - bound.ceiling
            span = bound.ceiling if bound.floor is None else max(bound.ceiling - bound.floor, 1e-9)
            flags.append(
                AnomalyFlag(
                    metric=name,
                    kind="ratio_threshold",
                    period_label=period_label,
                    value=value,
                    reference_value=bound.ceiling,
                    deviation=deviation,
                    severity=_severity_for(abs(deviation), span if span > 0 else abs(deviation) or 1.0),
                )
            )
    return flags


# --------------------------------------------------------------------------
# Simple linear-trend forecasting
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class ForecastResult:
    """An ordinary-least-squares line fit through `values` (indexed 0..n-1),
    extrapolated `periods_ahead` steps past the last given point."""

    slope: float
    intercept: float
    r_squared: float
    forecasted_values: list[float] = field(default_factory=list)


def linear_trend_forecast(values: list[float], periods_ahead: int) -> ForecastResult:
    """Fit a least-squares line to `values` (treated as one point per period,
    equally spaced) and extrapolate it `periods_ahead` periods forward.

    This is arithmetic on the stated history only — no seasonality, no
    external drivers, no market data. Raises ValueError if there are fewer
    than 2 points (a line needs two), periods_ahead < 1, or every x value is
    identical (impossible here since x is 0..n-1, kept as a defensive check).
    """
    n = len(values)
    if n < 2:
        raise ValueError("Need at least 2 historical values to fit a trend")
    if periods_ahead < 1:
        raise ValueError("periods_ahead must be at least 1")

    xs = list(range(n))
    mean_x = sum(xs) / n
    mean_y = sum(values) / n
    ss_xx = sum((x - mean_x) ** 2 for x in xs)
    if ss_xx == 0:
        raise ValueError("Cannot fit a trend with no variation in period index")
    ss_xy = sum((xs[i] - mean_x) * (values[i] - mean_y) for i in range(n))
    slope = ss_xy / ss_xx
    intercept = mean_y - slope * mean_x

    ss_tot = sum((v - mean_y) ** 2 for v in values)
    if ss_tot == 0:
        # A perfectly flat series: the line fits exactly (slope 0), so
        # R^2 is defined as 1.0 rather than the undefined 0/0.
        r_squared = 1.0
    else:
        ss_res = sum((values[i] - (intercept + slope * xs[i])) ** 2 for i in range(n))
        r_squared = 1.0 - ss_res / ss_tot

    forecasted = [intercept + slope * (n - 1 + step) for step in range(1, periods_ahead + 1)]
    return ForecastResult(slope=slope, intercept=intercept, r_squared=r_squared, forecasted_values=forecasted)
