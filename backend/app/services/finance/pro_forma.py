"""Deterministic post-merger balance sheet, ROIC and payback calculations.

Pure, typed, no I/O — same discipline as every other module in
app/services/finance/: every figure is a named, caller-supplied argument
(book values, consideration mix, EBIT, tax rate, incremental cash flow),
nothing is assumed or defaulted into existence, and meaningless inputs
raise ValueError rather than producing a plausible-looking number.

Three independent, separately testable functions:
  - compute_pro_forma_balance_sheet(): combines acquirer + target book
    balance sheets under standard purchase (acquisition) accounting —
    goodwill plugs the gap between purchase price and net identifiable
    assets acquired; the resulting pro forma equity is internally
    consistent with (and can be cross-checked against) the standard
    "acquirer equity + stock consideration issued" identity.
  - compute_roic(): NOPAT / invested capital, where invested capital is
    (pro forma equity + pro forma interest-bearing debt − pro forma cash).
  - compute_payback_period(): simple (non-discounted) years to recoup the
    cash actually paid out, from a stated annual incremental after-tax
    cash flow.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ProFormaBalanceSheetResult:
    target_net_identifiable_assets: float
    goodwill: float
    pro_forma_total_assets: float
    pro_forma_total_liabilities: float
    pro_forma_equity: float


def compute_pro_forma_balance_sheet(
    acquirer_assets: float,
    acquirer_liabilities: float,
    target_assets: float,
    target_liabilities: float,
    cash_consideration: float,
    new_debt_raised: float = 0.0,
    new_equity_issued: float = 0.0,
) -> ProFormaBalanceSheetResult:
    if acquirer_assets < 0 or target_assets < 0:
        raise ValueError("assets must be non-negative")
    if acquirer_liabilities < 0 or target_liabilities < 0:
        raise ValueError("liabilities must be non-negative")
    if cash_consideration < 0:
        raise ValueError("cash_consideration must be non-negative")
    if new_debt_raised < 0:
        raise ValueError("new_debt_raised must be non-negative")
    if new_equity_issued < 0:
        raise ValueError("new_equity_issued must be non-negative")
    total_consideration = cash_consideration + new_equity_issued
    if total_consideration <= 0:
        raise ValueError("total consideration (cash_consideration + new_equity_issued) must be positive")

    target_net_identifiable_assets = target_assets - target_liabilities
    goodwill = total_consideration - target_net_identifiable_assets

    pro_forma_total_assets = acquirer_assets + target_assets + goodwill - cash_consideration + new_debt_raised
    pro_forma_total_liabilities = acquirer_liabilities + target_liabilities + new_debt_raised
    pro_forma_equity = pro_forma_total_assets - pro_forma_total_liabilities

    return ProFormaBalanceSheetResult(
        target_net_identifiable_assets=target_net_identifiable_assets,
        goodwill=goodwill,
        pro_forma_total_assets=pro_forma_total_assets,
        pro_forma_total_liabilities=pro_forma_total_liabilities,
        pro_forma_equity=pro_forma_equity,
    )


def compute_roic(nopat: float, invested_capital: float) -> float:
    """Return on invested capital = NOPAT / invested capital.

    nopat may legitimately be negative (a loss-making combination);
    invested_capital must be strictly positive — ROIC on zero or negative
    invested capital is not a meaningful ratio.
    """
    if invested_capital <= 0:
        raise ValueError("invested_capital must be positive")
    return nopat / invested_capital


def compute_payback_period(net_cash_investment: float, annual_after_tax_cash_flow: float) -> float:
    """Simple (non-discounted) years to recoup the cash actually paid out.

    net_cash_investment must be non-negative (it is the cash actually
    spent — e.g. cash_consideration from the structuring assumptions).
    annual_after_tax_cash_flow must be strictly positive: a payback period
    is undefined (infinite) for a deal with zero or negative incremental
    cash flow, so that is rejected rather than returning inf or a
    negative "payback".
    """
    if net_cash_investment < 0:
        raise ValueError("net_cash_investment must be non-negative")
    if annual_after_tax_cash_flow <= 0:
        raise ValueError("annual_after_tax_cash_flow must be positive for a payback period to be defined")
    return net_cash_investment / annual_after_tax_cash_flow
