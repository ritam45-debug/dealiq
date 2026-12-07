"""Deterministic EPS accretion/dilution engine.

Pure functions: no I/O, no LLM, no stored state. Every function raises
ValueError on inputs that would produce a meaningless number. Rates are
decimals (0.12 = 12%), matching the convention in dcf.py / synergies.py.

Standard combination-accounting approach:
    incremental_financing_cost_pretax = cash_consideration * financing_rate
    incremental_financing_cost_after_tax = incremental_financing_cost_pretax * (1 - tax_rate)
    after_tax_synergies = pretax_synergies_annual * (1 - tax_rate)
    pro_forma_net_income = acquirer_net_income + target_net_income
                            + after_tax_synergies - incremental_financing_cost_after_tax
    pro_forma_shares = acquirer_shares_outstanding + new_shares_issued
    standalone_eps = acquirer_net_income / acquirer_shares_outstanding
    pro_forma_eps  = pro_forma_net_income / pro_forma_shares
    accretion_dilution_pct = (pro_forma_eps - standalone_eps) / standalone_eps

Every input (net income, share counts, consideration mix, financing rate,
tax rate, synergies) must be supplied by the caller — this module never
substitutes a default or an LLM-estimated figure. Callers tag the result
CALCULATED only if every input itself is a stored, sourced observation;
if any input (e.g. a synergy estimate) is itself ESTIMATED, the result as
a whole is ESTIMATED, since it inherits the least-certain input's class.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class AccretionDilutionResult:
    standalone_eps: float
    pro_forma_eps: float
    accretion_dilution_pct: float  # positive = accretive, negative = dilutive
    pro_forma_net_income: float
    pro_forma_shares_outstanding: float
    incremental_financing_cost_after_tax: float
    after_tax_synergies: float


def compute_accretion_dilution(
    acquirer_net_income: float,
    acquirer_shares_outstanding: float,
    target_net_income: float,
    cash_consideration: float,
    new_shares_issued: float,
    financing_rate: float,
    tax_rate: float,
    pretax_synergies_annual: float = 0.0,
) -> AccretionDilutionResult:
    if acquirer_shares_outstanding <= 0:
        raise ValueError("Acquirer shares outstanding must be positive")
    if acquirer_net_income == 0:
        raise ValueError("Acquirer net income cannot be zero (standalone EPS would be undefined)")
    if cash_consideration < 0:
        raise ValueError("Cash consideration cannot be negative")
    if new_shares_issued < 0:
        raise ValueError("New shares issued cannot be negative")
    if financing_rate < 0:
        raise ValueError("Financing rate cannot be negative")
    if not 0 <= tax_rate < 1:
        raise ValueError("Tax rate must be between 0 (inclusive) and 1 (exclusive)")
    if pretax_synergies_annual < 0:
        raise ValueError("Pretax synergies cannot be negative")

    pro_forma_shares = acquirer_shares_outstanding + new_shares_issued
    if pro_forma_shares <= 0:
        raise ValueError("Pro forma shares outstanding must be positive")

    incremental_financing_cost_pretax = cash_consideration * financing_rate
    incremental_financing_cost_after_tax = incremental_financing_cost_pretax * (1 - tax_rate)
    after_tax_synergies = pretax_synergies_annual * (1 - tax_rate)

    pro_forma_net_income = acquirer_net_income + target_net_income + after_tax_synergies - incremental_financing_cost_after_tax

    standalone_eps = acquirer_net_income / acquirer_shares_outstanding
    pro_forma_eps = pro_forma_net_income / pro_forma_shares
    accretion_dilution_pct = (pro_forma_eps - standalone_eps) / abs(standalone_eps)

    return AccretionDilutionResult(
        standalone_eps=standalone_eps,
        pro_forma_eps=pro_forma_eps,
        accretion_dilution_pct=accretion_dilution_pct,
        pro_forma_net_income=pro_forma_net_income,
        pro_forma_shares_outstanding=pro_forma_shares,
        incremental_financing_cost_after_tax=incremental_financing_cost_after_tax,
        after_tax_synergies=after_tax_synergies,
    )
