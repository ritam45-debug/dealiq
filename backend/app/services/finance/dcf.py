"""Deterministic FCFF-DCF valuation engine.

Pure functions: no I/O, no LLM, no stored state. Every function raises
ValueError on inputs that would produce a meaningless number.

This engine is structurally transparent on purpose: every quantity that
would otherwise be "assumed" by a model (forecast growth, margins, WACC
components, terminal growth) is a named, documented input the caller must
supply — never a hidden default. Callers (the Valuation Centre module) must
tag these as ESTIMATED provenance and allow the user to edit them; this
module only computes what follows deterministically from whatever inputs
it is given.

Formulas:
    Cost of equity (CAPM):      Re = Rf + beta * ERP
    After-tax cost of debt:     Rd_at = Rd * (1 - tax_rate)
    WACC:                       WACC = E/V * Re + D/V * Rd_at
    FCFF:                       EBIT*(1-tax) + D&A - Capex - ΔNWC
    Terminal value (Gordon):    TV_n = FCFF_n * (1+g) / (WACC - g)
    Enterprise value:           EV = sum(FCFF_t / (1+WACC)^t) + TV_n / (1+WACC)^n
    Equity value:               Equity = EV - Net debt - Minority interest + Non-operating assets
"""

from __future__ import annotations

from dataclasses import dataclass


# --------------------------------------------------------------------------
# WACC build-up
# --------------------------------------------------------------------------


def cost_of_equity_capm(risk_free_rate: float, beta: float, equity_risk_premium: float) -> float:
    """CAPM cost of equity: Rf + beta * ERP. All inputs are decimals (0.07 = 7%)."""
    if equity_risk_premium < 0:
        raise ValueError("Equity risk premium cannot be negative")
    if beta < 0:
        raise ValueError("Beta cannot be negative for this formula (short-biased betas are out of scope)")
    return risk_free_rate + beta * equity_risk_premium


def after_tax_cost_of_debt(pre_tax_cost_of_debt: float, tax_rate: float) -> float:
    """Rd * (1 - tax_rate)."""
    if not (0 <= tax_rate < 1):
        raise ValueError("Tax rate must be between 0 and 1 (exclusive of 1)")
    if pre_tax_cost_of_debt < 0:
        raise ValueError("Pre-tax cost of debt cannot be negative")
    return pre_tax_cost_of_debt * (1 - tax_rate)


def wacc(
    cost_of_equity: float,
    after_tax_cost_of_debt_: float,
    market_value_equity: float,
    market_value_debt: float,
) -> float:
    """Weighted average cost of capital, weighted by market value of equity and debt."""
    total = market_value_equity + market_value_debt
    if total <= 0:
        raise ValueError("Sum of equity and debt market values must be positive")
    if market_value_equity < 0 or market_value_debt < 0:
        raise ValueError("Market values of equity and debt cannot be negative")
    weight_equity = market_value_equity / total
    weight_debt = market_value_debt / total
    return weight_equity * cost_of_equity + weight_debt * after_tax_cost_of_debt_


# --------------------------------------------------------------------------
# FCFF
# --------------------------------------------------------------------------


def fcff(
    ebit: float,
    tax_rate: float,
    depreciation_amortisation: float,
    capex: float,
    change_in_net_working_capital: float,
) -> float:
    """Free cash flow to firm: EBIT*(1-t) + D&A - Capex - ΔNWC."""
    if not (0 <= tax_rate < 1):
        raise ValueError("Tax rate must be between 0 and 1 (exclusive of 1)")
    if depreciation_amortisation < 0:
        raise ValueError("D&A cannot be negative")
    if capex < 0:
        raise ValueError("Capex cannot be negative")
    nopat = ebit * (1 - tax_rate)
    return nopat + depreciation_amortisation - capex - change_in_net_working_capital


# --------------------------------------------------------------------------
# Forecast, terminal value, discounting
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class ForecastYear:
    """One year of the explicit forecast period."""

    year: int
    fcff: float


def terminal_value_gordon(final_year_fcff: float, wacc_: float, terminal_growth: float) -> float:
    """Gordon-growth terminal value as of the end of the explicit forecast period:
    FCFF_n * (1+g) / (WACC - g).
    """
    if terminal_growth >= wacc_:
        raise ValueError("Terminal growth rate must be less than WACC (Gordon growth model is undefined/explosive otherwise)")
    if final_year_fcff <= 0:
        raise ValueError("Final-year FCFF must be positive to apply the Gordon growth model")
    return final_year_fcff * (1 + terminal_growth) / (wacc_ - terminal_growth)


def discount_factor(wacc_: float, year: int) -> float:
    """1 / (1+WACC)^year."""
    if wacc_ <= -1:
        raise ValueError("WACC cannot be -100% or lower")
    if year < 0:
        raise ValueError("Year must be non-negative")
    return 1.0 / ((1 + wacc_) ** year)


def present_value_of_forecast(forecast: list[ForecastYear], wacc_: float) -> float:
    """Sum of discounted FCFF across the explicit forecast period."""
    if not forecast:
        raise ValueError("Forecast period cannot be empty")
    return sum(fy.fcff * discount_factor(wacc_, fy.year) for fy in forecast)


def enterprise_value_dcf(
    forecast: list[ForecastYear],
    wacc_: float,
    terminal_growth: float,
) -> dict[str, float]:
    """Full DCF build: PV of explicit forecast + PV of terminal value.

    Returns a breakdown dict so the caller can show its lineage rather than
    just a single number: {pv_explicit, terminal_value, pv_terminal, enterprise_value}.
    """
    if not forecast:
        raise ValueError("Forecast period cannot be empty")
    final_year = forecast[-1]
    tv = terminal_value_gordon(final_year.fcff, wacc_, terminal_growth)
    pv_explicit = present_value_of_forecast(forecast, wacc_)
    pv_terminal = tv * discount_factor(wacc_, final_year.year)
    return {
        "pv_explicit": pv_explicit,
        "terminal_value": tv,
        "pv_terminal": pv_terminal,
        "enterprise_value": pv_explicit + pv_terminal,
    }


# --------------------------------------------------------------------------
# Equity value bridge
# --------------------------------------------------------------------------


def equity_value_bridge(
    enterprise_value: float,
    total_debt: float,
    cash_and_equivalents: float,
    minority_interest: float = 0.0,
    non_operating_assets: float = 0.0,
) -> float:
    """Equity value = EV - net debt - minority interest + non-operating assets,
    where net debt = total debt - cash and equivalents.
    """
    if total_debt < 0 or cash_and_equivalents < 0:
        raise ValueError("Total debt and cash cannot be negative")
    if minority_interest < 0:
        raise ValueError("Minority interest cannot be negative")
    net_debt = total_debt - cash_and_equivalents
    return enterprise_value - net_debt - minority_interest + non_operating_assets


def equity_value_per_share(equity_value: float, shares_outstanding: float) -> float:
    """Equity value / diluted shares outstanding."""
    if shares_outstanding <= 0:
        raise ValueError("Shares outstanding must be positive")
    return equity_value / shares_outstanding


# --------------------------------------------------------------------------
# Sensitivity
# --------------------------------------------------------------------------


def sensitivity_grid(
    forecast: list[ForecastYear],
    wacc_values: list[float],
    terminal_growth_values: list[float],
) -> list[list[float]]:
    """Enterprise value for every (WACC, terminal growth) pair.

    Returns a grid indexed [wacc_index][growth_index]. Raises ValueError
    (bubbling up from enterprise_value_dcf) for any combination where
    terminal_growth >= wacc, rather than silently skipping it — the caller
    should choose ranges where every combination is valid, or catch and
    display the invalid cells explicitly.
    """
    if not wacc_values or not terminal_growth_values:
        raise ValueError("WACC and terminal-growth value lists cannot be empty")
    grid = []
    for w in wacc_values:
        row = []
        for g in terminal_growth_values:
            row.append(enterprise_value_dcf(forecast, w, g)["enterprise_value"])
        grid.append(row)
    return grid
