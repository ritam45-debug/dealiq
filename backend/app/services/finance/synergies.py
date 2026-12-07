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
    pretax_t         = ramp_schedule[t-1] * (cost_synergies_annual + revenue_synergies_annual * revenue_margin)
    after_tax_t       = pretax_t * (1 - tax_rate)
    integration_t     = integration_costs[t-1] if given, else 0 (a one-time/ramp-down cash
                        outflow, same tax treatment and discounting as the synergies)
    net_after_tax_t   = after_tax_t - integration_t * (1 - tax_rate)
    PV = sum_t( net_after_tax_t / (1 + discount_rate)^t )

compute_synergy_scenarios() runs the same calculation across several
named scenarios (e.g. "Conservative" / "Base" / "Aggressive") in one call,
so a caller can compare them side by side without repeated calls.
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
    integration_cost_pretax: float
    integration_cost_after_tax: float
    net_after_tax: float
    discount_factor: float
    present_value: float


@dataclass(frozen=True)
class SynergyPvResult:
    years: list[SynergyYear]
    total_after_tax_undiscounted: float
    total_integration_cost_after_tax: float
    net_after_tax_undiscounted: float
    present_value: float


def compute_synergy_pv(
    cost_synergies_annual: float,
    revenue_synergies_annual: float,
    revenue_synergy_margin: float,
    ramp_schedule: list[float],
    tax_rate: float,
    discount_rate: float,
    integration_costs: list[float] | None = None,
) -> SynergyPvResult:
    """Present value of a cost + revenue synergy program ramping in over
    `len(ramp_schedule)` years. `ramp_schedule` is the fraction of the
    full annual run-rate realised in each year (e.g. [0.5, 0.8, 1.0, 1.0]
    for a program that reaches full run-rate in year 3). Revenue synergies
    are converted to a margin contribution via `revenue_synergy_margin`
    (incremental revenue rarely drops straight to the bottom line) before
    tax; cost synergies are assumed to flow through pretax at 100%.

    `integration_costs`, if given, is a per-year pretax cash outflow
    (one-time transition/integration spend — severance, system migration,
    rebranding, etc.) aligned to the same years as `ramp_schedule` (must
    be exactly the same length; pass 0 for a year with no integration
    spend rather than omitting it, so the alignment is always explicit).
    It gets the same tax shield and discounting treatment as the
    synergies themselves, and is netted against them year by year.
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
    if integration_costs is not None:
        if len(integration_costs) != len(ramp_schedule):
            raise ValueError("integration_costs must be the same length as ramp_schedule (use 0 for a year with no spend)")
        if any(c < 0 for c in integration_costs):
            raise ValueError("integration_costs cannot be negative")

    years: list[SynergyYear] = []
    total_after_tax = 0.0
    total_integration_after_tax = 0.0
    net_total = 0.0
    pv_total = 0.0
    for i, frac in enumerate(ramp_schedule, start=1):
        pretax = frac * (cost_synergies_annual + revenue_synergies_annual * revenue_synergy_margin)
        after_tax = pretax * (1 - tax_rate)
        integration_pretax = integration_costs[i - 1] if integration_costs else 0.0
        integration_after_tax = integration_pretax * (1 - tax_rate)
        net_after_tax = after_tax - integration_after_tax
        discount_factor = 1 / (1 + discount_rate) ** i
        pv = net_after_tax * discount_factor
        years.append(
            SynergyYear(
                year=i,
                ramp_fraction=frac,
                pretax_synergies=pretax,
                after_tax_synergies=after_tax,
                integration_cost_pretax=integration_pretax,
                integration_cost_after_tax=integration_after_tax,
                net_after_tax=net_after_tax,
                discount_factor=discount_factor,
                present_value=pv,
            )
        )
        total_after_tax += after_tax
        total_integration_after_tax += integration_after_tax
        net_total += net_after_tax
        pv_total += pv

    return SynergyPvResult(
        years=years,
        total_after_tax_undiscounted=total_after_tax,
        total_integration_cost_after_tax=total_integration_after_tax,
        net_after_tax_undiscounted=net_total,
        present_value=pv_total,
    )


@dataclass(frozen=True)
class SynergyScenario:
    """One named scenario's full set of inputs to compute_synergy_pv()."""

    name: str
    cost_synergies_annual: float
    revenue_synergies_annual: float
    revenue_synergy_margin: float
    ramp_schedule: list[float]
    tax_rate: float
    discount_rate: float
    integration_costs: list[float] | None = None


@dataclass(frozen=True)
class NamedSynergyResult:
    name: str
    result: SynergyPvResult


def compute_synergy_scenarios(scenarios: list[SynergyScenario]) -> list[NamedSynergyResult]:
    """Runs compute_synergy_pv() once per named scenario, so a caller can
    compare e.g. "Conservative" / "Base" / "Aggressive" side by side from
    a single call. Scenario names must be unique and non-empty; each
    scenario's own inputs are validated by compute_synergy_pv() itself
    (a bad scenario's ValueError is re-raised with its name prefixed, so
    the caller knows exactly which scenario failed)."""
    if not scenarios:
        raise ValueError("scenarios must be a non-empty list")
    seen: set[str] = set()
    for s in scenarios:
        if not s.name or not s.name.strip():
            raise ValueError("every scenario must have a non-empty name")
        if s.name in seen:
            raise ValueError(f"duplicate scenario name: {s.name!r}")
        seen.add(s.name)

    results: list[NamedSynergyResult] = []
    for s in scenarios:
        try:
            r = compute_synergy_pv(
                cost_synergies_annual=s.cost_synergies_annual,
                revenue_synergies_annual=s.revenue_synergies_annual,
                revenue_synergy_margin=s.revenue_synergy_margin,
                ramp_schedule=s.ramp_schedule,
                tax_rate=s.tax_rate,
                discount_rate=s.discount_rate,
                integration_costs=s.integration_costs,
            )
        except ValueError as e:
            raise ValueError(f"scenario {s.name!r}: {e}") from e
        results.append(NamedSynergyResult(name=s.name, result=r))
    return results
