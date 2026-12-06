"""Deterministic comparable-companies (CCA) and precedent-transaction helpers,
plus a football-field range combiner.

Pure functions: no I/O, no LLM, no stored state. Every function raises
ValueError on inputs that would produce a meaningless number.

Callers are responsible for only passing in multiples computed from real,
sourced enterprise values (not fabricated market caps) — this module just
does arithmetic on whatever it is given, and documents that discipline in
each docstring rather than enforcing it structurally (it can't know where
its inputs came from).
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass


# --------------------------------------------------------------------------
# Multiples from peer / precedent observations
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class PeerMultiple:
    """One peer's (or one precedent deal's) multiple for a single metric,
    e.g. Mrs Bector's EV/EBITDA of 9.1x for FY2024."""

    label: str
    multiple: float


def multiple_from_ev(enterprise_value: float, metric_value: float) -> float:
    """EV / metric (EBITDA, revenue, etc.). Metric must be positive — a loss-making
    peer's EV/EBITDA is not meaningful and should be excluded by the caller, not
    silently computed here as a negative or infinite multiple."""
    if metric_value <= 0:
        raise ValueError("Metric value must be positive to compute an EV multiple")
    if enterprise_value < 0:
        raise ValueError("Enterprise value cannot be negative")
    return enterprise_value / metric_value


def price_to_earnings(market_cap: float, net_profit: float) -> float:
    """Market cap / net profit (P/E). Net profit must be positive."""
    if net_profit <= 0:
        raise ValueError("Net profit must be positive to compute a P/E multiple")
    if market_cap < 0:
        raise ValueError("Market cap cannot be negative")
    return market_cap / net_profit


def peer_summary_multiple(peers: list[PeerMultiple], method: str = "median") -> float:
    """Summarise a set of peer multiples into one representative multiple.

    method: "median" (default, robust to outliers) or "mean".
    """
    if not peers:
        raise ValueError("Peer multiple list cannot be empty")
    values = [p.multiple for p in peers]
    if method == "median":
        return statistics.median(values)
    if method == "mean":
        return statistics.mean(values)
    raise ValueError(f"Unknown method '{method}'; expected 'median' or 'mean'")


def implied_enterprise_value(summary_multiple: float, target_metric_value: float) -> float:
    """Apply a peer/precedent multiple to the target's own metric to get an implied EV."""
    if target_metric_value <= 0:
        raise ValueError("Target metric value must be positive")
    if summary_multiple < 0:
        raise ValueError("Summary multiple cannot be negative")
    return summary_multiple * target_metric_value


# --------------------------------------------------------------------------
# Comparable Companies Analysis (CCA) and Precedent Transactions ranges
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class ValuationRange:
    """A low/mid/high enterprise-value (or equity-value) range from one method,
    for display in a football-field chart."""

    method: str
    low: float
    mid: float
    high: float

    def __post_init__(self):
        if not (self.low <= self.mid <= self.high):
            raise ValueError(f"ValuationRange for '{self.method}' must satisfy low <= mid <= high")


def cca_range(peers: list[PeerMultiple], target_metric_value: float, spread: float = 0.10) -> ValuationRange:
    """Comparable-companies range: low/high are the summary multiple +/- `spread`
    (default 10%) applied to the target metric; mid uses the median multiple
    straight. This keeps the range a transparent function of the peer set
    rather than an opaque percentile pick.
    """
    if not (0 <= spread < 1):
        raise ValueError("Spread must be between 0 and 1 (exclusive of 1)")
    median_multiple = peer_summary_multiple(peers, method="median")
    mid = implied_enterprise_value(median_multiple, target_metric_value)
    low = implied_enterprise_value(median_multiple * (1 - spread), target_metric_value)
    high = implied_enterprise_value(median_multiple * (1 + spread), target_metric_value)
    return ValuationRange(method="Comparable Companies", low=low, mid=mid, high=high)


def precedent_transactions_range(deal_multiples: list[PeerMultiple], target_metric_value: float, spread: float = 0.10) -> ValuationRange:
    """Precedent-transactions range: same mechanics as cca_range, applied to
    multiples paid in completed/announced M&A deals rather than public-market
    trading multiples. Precedent multiples typically embed a control premium,
    so they are kept as a separate method rather than pooled with CCA.
    """
    if not (0 <= spread < 1):
        raise ValueError("Spread must be between 0 and 1 (exclusive of 1)")
    median_multiple = peer_summary_multiple(deal_multiples, method="median")
    mid = implied_enterprise_value(median_multiple, target_metric_value)
    low = implied_enterprise_value(median_multiple * (1 - spread), target_metric_value)
    high = implied_enterprise_value(median_multiple * (1 + spread), target_metric_value)
    return ValuationRange(method="Precedent Transactions", low=low, mid=mid, high=high)


def dcf_range(low: float, mid: float, high: float) -> ValuationRange:
    """Wrap a DCF sensitivity grid's min/base-case/max enterprise values as a
    ValuationRange for the football field (the DCF engine itself lives in dcf.py)."""
    return ValuationRange(method="DCF", low=low, mid=mid, high=high)


def football_field(ranges: list[ValuationRange]) -> list[ValuationRange]:
    """Pass-through that validates and orders a set of ranges for charting
    (lowest `low` first). Exists so the API/frontend layer has one function
    to call rather than re-deriving ordering logic."""
    if not ranges:
        raise ValueError("Football field needs at least one valuation range")
    return sorted(ranges, key=lambda r: r.low)
