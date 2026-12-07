"""Deterministic synergy present-value engine.

Pure functions: no I/O, no LLM, no stored state. Every function raises
ValueError on inputs that would produce a meaningless number. Rates are
decimals (0.12 = 12%), matching the convention in dcf.py.

This is structurally the same discipline as the DCF engine: a synergy
estimate is only ever as good as its assumptions (annual run-rate, ramp
schedule, margin on revenue synergies, discount rate), and every one of
those is a named, documented input the caller supplies — never a hidden
default or an LLM-invented figure. Callers must tag the result ESTIMATED
(it rests on assumptions, however reasonable) rather than CALCULATED.

Formula, per year t = 1..N (N = len(ramp_schedule)):
    pretax_t   = ramp_schedule[t-1] * (cost_synergies_annual + revenue_synergies_annual * revenue_margin)
    after_tax_t = pretax_t * (1 - tax_rate)
    PV = sum_t( after_tax_t / (1 + discount_rate)^t )
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SynergyYear:
    """One year of the synergy ramp, in whatever currency unit the inputs used."""

    year: int
    ramp_fraction: float
    pretax_synergies: float
    after_tax_synergies: float
    discount_factor: float
    present_value: float


@dataclass(frozen=True)
class SynergyPvResult:
    years: list[SynergyYear]
    total_after_tax_undiscounted: float
    present_value: float


def compute_synergy_pv(
    cost_synergies_annual: float,
    revenue_synergies_annual: float,
    revenue_synergy_margin: float,
    ramp_schedule: list[float],
    tax_rate: float,
    discount_rate: float,
) -> SynergyPvResult:
    """Present value of a cost + revenue synergy program ramping in over
    `len(ramp_schedule)` years. `ramp_schedule` is the fraction of the
    full annual run-rate realised in each year (e.g. [0.5, 0.8, 1.0, 1.0]
    for a program that reaches full run-rate in year 3). Revenue synergies
    are converted to a margin contribution via `revenue_synergy_margin`
    (incremental revenue rarely drops straight to the bottom line) before
    tax; cost synergies are assumed to flow through pretax at 100%.
    """
    if cost_synergies_annual < 0:
        raise ValueError("Annual cost synergies cannot be negative")
    if revenue_synergies_annual < 0:
        raise ValueError("Annual revenue synergies cannot be negative")
    if not 0 <= revenue_synergy_margin <= 1:
        raise ValueError("Revenue synergy margin must be between 0 and 1")
    if not ramp_schedule:
        raise ValueError("Ramp schedule must have at least one year")
    if any(f < 0 for f in ramp_schedule):
        raise ValueError("Ramp schedule fractions cannot be negative")
    if not 0 <= tax_rate < 1:
        raise ValueError("Tax rate must be between 0 (inclusive) and 1 (exclusive)")
    if discount_rate <= 0:
        raise ValueError("Discount rate must be positive")

    years: list[SynergyYear] = []
    total_after_tax = 0.0
    pv_total = 0.0
    for i, frac in enumerate(ramp_schedule, start=1):
        pretax = frac * (cost_synergies_annual + revenue_synergies_annual * revenue_synergy_margin)
        after_tax = pretax * (1 - tax_rate)
        discount_factor = 1 / (1 + discount_rate) ** i
        pv = after_tax * discount_factor
        years.append(SynergyYear(year=i, ramp_fraction=frac, pretax_synergies=pretax, after_tax_synergies=after_tax, discount_factor=discount_factor, present_value=pv))
        total_after_tax += after_tax
        pv_total += pv

    return SynergyPvResult(years=years, total_after_tax_undiscounted=total_after_tax, present_value=pv_total)
