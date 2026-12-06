"""Deterministic financial-ratio functions: profitability, liquidity, leverage,
efficiency, common-size and horizontal (trend) analysis.

Pure functions: no I/O, no LLM, no stored state. Every function raises
ValueError on inputs that would produce a meaningless or undefined ratio
(division by zero, a negative base that makes the ratio uninterpretable,
etc.) rather than silently returning NaN/inf or a fabricated number.

All ratios are expressed as decimals (0.15 = 15%) unless the docstring says
otherwise. Callers (the API layer / Financial Analysis module) are
responsible for attaching CalculatedMetric provenance and the input
Observation IDs; this module only computes.
"""

from __future__ import annotations

from dataclasses import dataclass


# --------------------------------------------------------------------------
# Profitability
# --------------------------------------------------------------------------


def gross_margin(gross_profit: float, revenue: float) -> float:
    """Gross profit / revenue."""
    if revenue <= 0:
        raise ValueError("Revenue must be positive for gross margin")
    return gross_profit / revenue


def ebitda_margin(ebitda: float, revenue: float) -> float:
    """EBITDA / revenue."""
    if revenue <= 0:
        raise ValueError("Revenue must be positive for EBITDA margin")
    return ebitda / revenue


def net_margin(net_profit: float, revenue: float) -> float:
    """Net profit / revenue."""
    if revenue <= 0:
        raise ValueError("Revenue must be positive for net margin")
    return net_profit / revenue


def return_on_equity(net_profit: float, shareholders_equity: float) -> float:
    """Net profit / shareholders' equity (ROE)."""
    if shareholders_equity <= 0:
        raise ValueError("Shareholders' equity must be positive for ROE")
    return net_profit / shareholders_equity


def return_on_assets(net_profit: float, total_assets: float) -> float:
    """Net profit / total assets (ROA)."""
    if total_assets <= 0:
        raise ValueError("Total assets must be positive for ROA")
    return net_profit / total_assets


def return_on_capital_employed(ebit: float, total_assets: float, current_liabilities: float) -> float:
    """EBIT / capital employed, where capital employed = total assets - current liabilities (ROCE)."""
    capital_employed = total_assets - current_liabilities
    if capital_employed <= 0:
        raise ValueError("Capital employed (total assets - current liabilities) must be positive for ROCE")
    return ebit / capital_employed


# --------------------------------------------------------------------------
# Liquidity
# --------------------------------------------------------------------------


def current_ratio(current_assets: float, current_liabilities: float) -> float:
    """Current assets / current liabilities."""
    if current_liabilities <= 0:
        raise ValueError("Current liabilities must be positive for the current ratio")
    if current_assets < 0:
        raise ValueError("Current assets cannot be negative")
    return current_assets / current_liabilities


def quick_ratio(current_assets: float, inventories: float, current_liabilities: float) -> float:
    """(Current assets - inventories) / current liabilities. Also known as the acid-test ratio."""
    if current_liabilities <= 0:
        raise ValueError("Current liabilities must be positive for the quick ratio")
    quick_assets = current_assets - inventories
    if quick_assets < 0:
        raise ValueError("Inventories cannot exceed current assets")
    return quick_assets / current_liabilities


def cash_ratio(cash_and_equivalents: float, current_liabilities: float) -> float:
    """Cash and cash equivalents / current liabilities."""
    if current_liabilities <= 0:
        raise ValueError("Current liabilities must be positive for the cash ratio")
    if cash_and_equivalents < 0:
        raise ValueError("Cash and cash equivalents cannot be negative")
    return cash_and_equivalents / current_liabilities


# --------------------------------------------------------------------------
# Leverage
# --------------------------------------------------------------------------


def debt_to_equity(total_debt: float, shareholders_equity: float) -> float:
    """Total debt / shareholders' equity."""
    if shareholders_equity <= 0:
        raise ValueError("Shareholders' equity must be positive for debt-to-equity")
    if total_debt < 0:
        raise ValueError("Total debt cannot be negative")
    return total_debt / shareholders_equity


def debt_to_assets(total_debt: float, total_assets: float) -> float:
    """Total debt / total assets."""
    if total_assets <= 0:
        raise ValueError("Total assets must be positive for debt-to-assets")
    if total_debt < 0:
        raise ValueError("Total debt cannot be negative")
    return total_debt / total_assets


def interest_coverage(ebit: float, interest_expense: float) -> float:
    """EBIT / interest expense. Undefined (and not computed) when there is no interest expense."""
    if interest_expense <= 0:
        raise ValueError("Interest expense must be positive for interest coverage")
    return ebit / interest_expense


def net_debt_to_ebitda(total_debt: float, cash_and_equivalents: float, ebitda: float) -> float:
    """(Total debt - cash) / EBITDA."""
    if ebitda <= 0:
        raise ValueError("EBITDA must be positive for net-debt-to-EBITDA")
    return (total_debt - cash_and_equivalents) / ebitda


# --------------------------------------------------------------------------
# Efficiency
# --------------------------------------------------------------------------


def asset_turnover(revenue: float, total_assets: float) -> float:
    """Revenue / total assets."""
    if total_assets <= 0:
        raise ValueError("Total assets must be positive for asset turnover")
    return revenue / total_assets


def inventory_days(inventories: float, cost_of_goods_sold: float, period_days: int = 365) -> float:
    """Average days inventory is held: inventories / COGS * period_days."""
    if cost_of_goods_sold <= 0:
        raise ValueError("Cost of goods sold must be positive for inventory days")
    if inventories < 0:
        raise ValueError("Inventories cannot be negative")
    if period_days <= 0:
        raise ValueError("Period days must be positive")
    return inventories / cost_of_goods_sold * period_days


def receivable_days(trade_receivables: float, revenue: float, period_days: int = 365) -> float:
    """Average collection period: trade receivables / revenue * period_days."""
    if revenue <= 0:
        raise ValueError("Revenue must be positive for receivable days")
    if trade_receivables < 0:
        raise ValueError("Trade receivables cannot be negative")
    if period_days <= 0:
        raise ValueError("Period days must be positive")
    return trade_receivables / revenue * period_days


def payable_days(trade_payables: float, cost_of_goods_sold: float, period_days: int = 365) -> float:
    """Average payment period: trade payables / COGS * period_days."""
    if cost_of_goods_sold <= 0:
        raise ValueError("Cost of goods sold must be positive for payable days")
    if trade_payables < 0:
        raise ValueError("Trade payables cannot be negative")
    if period_days <= 0:
        raise ValueError("Period days must be positive")
    return trade_payables / cost_of_goods_sold * period_days


def cash_conversion_cycle(inv_days: float, recv_days: float, pay_days: float) -> float:
    """Inventory days + receivable days - payable days."""
    return inv_days + recv_days - pay_days


# --------------------------------------------------------------------------
# Common-size and horizontal (trend) analysis
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class LineItem:
    """One labeled value in a financial statement, for common-size/trend analysis."""

    label: str
    value: float


def common_size(line_items: list[LineItem], base: float) -> dict[str, float]:
    """Express each line item as a fraction of `base` (e.g. revenue for a P&L,
    total assets for a balance sheet). Returns {label: fraction}.
    """
    if base <= 0:
        raise ValueError("Common-size base (e.g. revenue or total assets) must be positive")
    return {item.label: item.value / base for item in line_items}


def horizontal_growth(current: dict[str, float], prior: dict[str, float]) -> dict[str, float]:
    """Year-on-year growth per line item, matched by label.

    Only labels present in both periods are returned. Raises ValueError if
    no labels overlap (nothing to compare), or if a prior-period value is
    not positive (growth is undefined/misleading from a zero or negative base).
    """
    shared = set(current) & set(prior)
    if not shared:
        raise ValueError("No matching line items between the two periods to compare")
    result = {}
    for label in shared:
        prior_value = prior[label]
        if prior_value <= 0:
            raise ValueError(f"Prior-period value for '{label}' must be positive to compute growth")
        result[label] = current[label] / prior_value - 1.0
    return result


def trend_index(values: list[float], base_index: int = 0) -> list[float]:
    """Index a time series of values to the value at `base_index` = 100.

    E.g. trend_index([100, 110, 121]) -> [100.0, 110.0, 121.0]
    """
    if not values:
        raise ValueError("Values list cannot be empty")
    if not (0 <= base_index < len(values)):
        raise ValueError("base_index out of range")
    base = values[base_index]
    if base <= 0:
        raise ValueError("Base-period value must be positive to build a trend index")
    return [v / base * 100.0 for v in values]
