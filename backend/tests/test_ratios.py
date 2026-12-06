"""Unit tests for app.services.finance.ratios — every expected value here is
hand-calculated, not copied from the function under test.
"""

import pytest

from app.services.finance import ratios as r


# --------------------------------------------------------------------------
# Profitability
# --------------------------------------------------------------------------


def test_gross_margin():
    # 400 / 1000 = 0.40
    assert r.gross_margin(400, 1000) == pytest.approx(0.40)


def test_ebitda_margin_tcpl_fy24():
    # Real sourced figures: EBITDA 2323 cr / Revenue 15206 cr
    assert r.ebitda_margin(2323, 15206) == pytest.approx(0.15279, abs=1e-4)


def test_ebitda_margin_rejects_nonpositive_revenue():
    with pytest.raises(ValueError):
        r.ebitda_margin(100, 0)


def test_net_margin():
    assert r.net_margin(150, 1000) == pytest.approx(0.15)


def test_return_on_equity():
    # 200 / 800 = 0.25
    assert r.return_on_equity(200, 800) == pytest.approx(0.25)


def test_return_on_equity_rejects_nonpositive_equity():
    with pytest.raises(ValueError):
        r.return_on_equity(100, -50)


def test_return_on_assets():
    assert r.return_on_assets(100, 2000) == pytest.approx(0.05)


def test_return_on_capital_employed():
    # EBIT 300, total assets 2000, current liabilities 500 -> capital employed 1500
    # 300 / 1500 = 0.20
    assert r.return_on_capital_employed(300, 2000, 500) == pytest.approx(0.20)


def test_return_on_capital_employed_rejects_zero_capital_employed():
    with pytest.raises(ValueError):
        r.return_on_capital_employed(100, 500, 500)


# --------------------------------------------------------------------------
# Liquidity
# --------------------------------------------------------------------------


def test_current_ratio():
    assert r.current_ratio(600, 300) == pytest.approx(2.0)


def test_current_ratio_rejects_nonpositive_liabilities():
    with pytest.raises(ValueError):
        r.current_ratio(600, 0)


def test_quick_ratio():
    # (600 - 200) / 300 = 400/300 = 1.3333...
    assert r.quick_ratio(600, 200, 300) == pytest.approx(1.33333, abs=1e-4)


def test_quick_ratio_rejects_inventory_exceeding_current_assets():
    with pytest.raises(ValueError):
        r.quick_ratio(100, 150, 50)


def test_cash_ratio():
    assert r.cash_ratio(90, 300) == pytest.approx(0.30)


# --------------------------------------------------------------------------
# Leverage
# --------------------------------------------------------------------------


def test_debt_to_equity():
    assert r.debt_to_equity(400, 800) == pytest.approx(0.5)


def test_debt_to_equity_rejects_nonpositive_equity():
    with pytest.raises(ValueError):
        r.debt_to_equity(400, 0)


def test_debt_to_assets():
    assert r.debt_to_assets(500, 2000) == pytest.approx(0.25)


def test_interest_coverage():
    # EBIT 300 / interest 60 = 5.0
    assert r.interest_coverage(300, 60) == pytest.approx(5.0)


def test_interest_coverage_rejects_zero_interest():
    with pytest.raises(ValueError):
        r.interest_coverage(300, 0)


def test_net_debt_to_ebitda():
    # (500 - 100) / 200 = 2.0
    assert r.net_debt_to_ebitda(500, 100, 200) == pytest.approx(2.0)


# --------------------------------------------------------------------------
# Efficiency
# --------------------------------------------------------------------------


def test_asset_turnover():
    assert r.asset_turnover(1000, 2000) == pytest.approx(0.5)


def test_inventory_days():
    # inventories 200, COGS 2000, 365 days -> 200/2000*365 = 36.5
    assert r.inventory_days(200, 2000, 365) == pytest.approx(36.5)


def test_receivable_days():
    # receivables 150, revenue 1500, 365 days -> 150/1500*365 = 36.5
    assert r.receivable_days(150, 1500, 365) == pytest.approx(36.5)


def test_payable_days():
    # payables 300, COGS 2000, 365 -> 300/2000*365 = 54.75
    assert r.payable_days(300, 2000, 365) == pytest.approx(54.75)


def test_cash_conversion_cycle():
    # 36.5 + 36.5 - 54.75 = 18.25
    assert r.cash_conversion_cycle(36.5, 36.5, 54.75) == pytest.approx(18.25)


# --------------------------------------------------------------------------
# Common-size / horizontal (trend)
# --------------------------------------------------------------------------


def test_common_size():
    items = [r.LineItem("COGS", 600), r.LineItem("SG&A", 200)]
    result = r.common_size(items, base=1000)
    assert result == {"COGS": pytest.approx(0.6), "SG&A": pytest.approx(0.2)}


def test_common_size_rejects_nonpositive_base():
    with pytest.raises(ValueError):
        r.common_size([r.LineItem("x", 10)], base=0)


def test_horizontal_growth():
    current = {"revenue": 15206, "ebitda": 2323}
    prior = {"revenue": 13783, "ebitda": 1874}
    result = r.horizontal_growth(current, prior)
    # 15206/13783 - 1 = 0.103244...
    assert result["revenue"] == pytest.approx(0.10324, abs=1e-4)
    # 2323/1874 - 1 = 0.239594...
    assert result["ebitda"] == pytest.approx(0.23959, abs=1e-4)


def test_horizontal_growth_rejects_no_overlap():
    with pytest.raises(ValueError):
        r.horizontal_growth({"a": 1}, {"b": 2})


def test_horizontal_growth_rejects_nonpositive_prior():
    with pytest.raises(ValueError):
        r.horizontal_growth({"a": 10}, {"a": 0})


def test_trend_index():
    result = r.trend_index([100, 110, 121])
    assert result == [pytest.approx(100.0), pytest.approx(110.0), pytest.approx(121.0)]


def test_trend_index_custom_base():
    result = r.trend_index([80, 100, 120], base_index=1)
    assert result == [pytest.approx(80.0), pytest.approx(100.0), pytest.approx(120.0)]


def test_trend_index_rejects_empty():
    with pytest.raises(ValueError):
        r.trend_index([])


def test_trend_index_rejects_out_of_range_base():
    with pytest.raises(ValueError):
        r.trend_index([1, 2, 3], base_index=5)
