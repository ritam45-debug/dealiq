import pytest

from app.services.finance.pro_forma import (
    compute_payback_period,
    compute_pro_forma_balance_sheet,
    compute_roic,
)


def test_compute_pro_forma_balance_sheet_matches_hand_calculated_reference():
    # Acquirer: assets 5000, liabilities 2000 -> equity 3000
    # Target:   assets 1200, liabilities 400  -> net identifiable assets 800
    # Consideration: 900 cash + 200 new equity issued = 1100 total
    # new_debt_raised: 300 (funds part of the cash consideration)
    # goodwill = 1100 - 800 = 300
    # pro_forma_assets = 5000 + 1200 + 300 - 900 + 300 = 5900
    # pro_forma_liabilities = 2000 + 400 + 300 = 2700
    # pro_forma_equity = 5900 - 2700 = 3200 == acquirer_equity(3000) + new_equity_issued(200)
    result = compute_pro_forma_balance_sheet(
        acquirer_assets=5000,
        acquirer_liabilities=2000,
        target_assets=1200,
        target_liabilities=400,
        cash_consideration=900,
        new_debt_raised=300,
        new_equity_issued=200,
    )
    assert result.target_net_identifiable_assets == pytest.approx(800.0)
    assert result.goodwill == pytest.approx(300.0)
    assert result.pro_forma_total_assets == pytest.approx(5900.0)
    assert result.pro_forma_total_liabilities == pytest.approx(2700.0)
    assert result.pro_forma_equity == pytest.approx(3200.0)
    # Internal consistency check: equity = acquirer_equity + new_equity_issued.
    acquirer_equity = 5000 - 2000
    assert result.pro_forma_equity == pytest.approx(acquirer_equity + 200)


def test_compute_pro_forma_balance_sheet_all_cash_deal():
    # All-cash, no new debt: goodwill = cash_consideration - target_net_assets.
    result = compute_pro_forma_balance_sheet(
        acquirer_assets=1000,
        acquirer_liabilities=300,
        target_assets=400,
        target_liabilities=100,
        cash_consideration=500,
    )
    assert result.target_net_identifiable_assets == pytest.approx(300.0)
    assert result.goodwill == pytest.approx(200.0)  # 500 - 300
    assert result.pro_forma_total_assets == pytest.approx(1000 + 400 + 200 - 500)
    assert result.pro_forma_total_liabilities == pytest.approx(300 + 100)
    assert result.pro_forma_equity == pytest.approx(700.0)  # acquirer_equity (700) + 0 new equity


@pytest.mark.parametrize(
    "kwargs,match",
    [
        ({"acquirer_assets": -1, "acquirer_liabilities": 0, "target_assets": 0, "target_liabilities": 0, "cash_consideration": 10}, "assets"),
        ({"acquirer_assets": 0, "acquirer_liabilities": -1, "target_assets": 0, "target_liabilities": 0, "cash_consideration": 10}, "liabilities"),
        ({"acquirer_assets": 100, "acquirer_liabilities": 0, "target_assets": 100, "target_liabilities": 0, "cash_consideration": -1}, "cash_consideration"),
        ({"acquirer_assets": 100, "acquirer_liabilities": 0, "target_assets": 100, "target_liabilities": 0, "cash_consideration": 10, "new_debt_raised": -1}, "new_debt_raised"),
        ({"acquirer_assets": 100, "acquirer_liabilities": 0, "target_assets": 100, "target_liabilities": 0, "cash_consideration": 10, "new_equity_issued": -1}, "new_equity_issued"),
        ({"acquirer_assets": 100, "acquirer_liabilities": 0, "target_assets": 100, "target_liabilities": 0, "cash_consideration": 0, "new_equity_issued": 0}, "consideration"),
    ],
)
def test_compute_pro_forma_balance_sheet_rejects_bad_inputs(kwargs, match):
    with pytest.raises(ValueError, match=match):
        compute_pro_forma_balance_sheet(**kwargs)


def test_compute_roic_matches_reference():
    assert compute_roic(nopat=500, invested_capital=4000) == pytest.approx(0.125)


def test_compute_roic_allows_negative_nopat():
    assert compute_roic(nopat=-100, invested_capital=1000) == pytest.approx(-0.1)


@pytest.mark.parametrize("invested_capital", [0, -500])
def test_compute_roic_rejects_non_positive_invested_capital(invested_capital):
    with pytest.raises(ValueError, match="invested_capital"):
        compute_roic(nopat=100, invested_capital=invested_capital)


def test_compute_payback_period_matches_reference():
    assert compute_payback_period(net_cash_investment=900, annual_after_tax_cash_flow=180) == pytest.approx(5.0)


def test_compute_payback_period_rejects_negative_investment():
    with pytest.raises(ValueError, match="net_cash_investment"):
        compute_payback_period(net_cash_investment=-10, annual_after_tax_cash_flow=100)


@pytest.mark.parametrize("annual_after_tax_cash_flow", [0, -50])
def test_compute_payback_period_rejects_non_positive_cash_flow(annual_after_tax_cash_flow):
    with pytest.raises(ValueError, match="annual_after_tax_cash_flow"):
        compute_payback_period(net_cash_investment=100, annual_after_tax_cash_flow=annual_after_tax_cash_flow)
