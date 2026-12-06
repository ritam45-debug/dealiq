"""Unit tests for app.services.finance.dcf — expected values hand-calculated."""

import pytest

from app.services.finance import dcf


# --------------------------------------------------------------------------
# WACC build-up
# --------------------------------------------------------------------------


def test_cost_of_equity_capm():
    # Rf 7%, beta 1.1, ERP 6% -> 0.07 + 1.1*0.06 = 0.136
    assert dcf.cost_of_equity_capm(0.07, 1.1, 0.06) == pytest.approx(0.136)


def test_cost_of_equity_capm_rejects_negative_beta():
    with pytest.raises(ValueError):
        dcf.cost_of_equity_capm(0.07, -0.5, 0.06)


def test_after_tax_cost_of_debt():
    # 8% * (1 - 0.25) = 0.06
    assert dcf.after_tax_cost_of_debt(0.08, 0.25) == pytest.approx(0.06)


def test_after_tax_cost_of_debt_rejects_bad_tax_rate():
    with pytest.raises(ValueError):
        dcf.after_tax_cost_of_debt(0.08, 1.0)


def test_wacc():
    # Re=13.6%, Rd_at=6%, E=800, D=200 -> weight_e=0.8, weight_d=0.2
    # 0.8*0.136 + 0.2*0.06 = 0.1088 + 0.012 = 0.1208
    result = dcf.wacc(0.136, 0.06, 800, 200)
    assert result == pytest.approx(0.1208)


def test_wacc_all_equity():
    assert dcf.wacc(0.15, 0.08, 1000, 0) == pytest.approx(0.15)


def test_wacc_rejects_zero_total_capital():
    with pytest.raises(ValueError):
        dcf.wacc(0.1, 0.05, 0, 0)


# --------------------------------------------------------------------------
# FCFF
# --------------------------------------------------------------------------


def test_fcff():
    # EBIT 1000, tax 25%, D&A 100, Capex 150, ΔNWC 20
    # NOPAT = 750; FCFF = 750 + 100 - 150 - 20 = 680
    assert dcf.fcff(1000, 0.25, 100, 150, 20) == pytest.approx(680)


def test_fcff_negative_nwc_change_adds_cash():
    # ΔNWC = -30 (working capital released) -> FCFF = 750+100-150-(-30) = 730
    assert dcf.fcff(1000, 0.25, 100, 150, -30) == pytest.approx(730)


def test_fcff_rejects_negative_capex():
    with pytest.raises(ValueError):
        dcf.fcff(1000, 0.25, 100, -10, 0)


# --------------------------------------------------------------------------
# Terminal value / discounting
# --------------------------------------------------------------------------


def test_terminal_value_gordon():
    # FCFF_n=680, wacc=12%, g=4% -> 680*1.04/(0.12-0.04) = 707.2/0.08 = 8840
    assert dcf.terminal_value_gordon(680, 0.12, 0.04) == pytest.approx(8840.0)


def test_terminal_value_rejects_growth_above_wacc():
    with pytest.raises(ValueError):
        dcf.terminal_value_gordon(680, 0.08, 0.08)


def test_discount_factor_year_zero():
    assert dcf.discount_factor(0.10, 0) == pytest.approx(1.0)


def test_discount_factor_year_two():
    # 1/1.1^2 = 0.826446...
    assert dcf.discount_factor(0.10, 2) == pytest.approx(0.826446, abs=1e-5)


def test_present_value_of_forecast():
    forecast = [
        dcf.ForecastYear(year=1, fcff=100),
        dcf.ForecastYear(year=2, fcff=110),
    ]
    # 100/1.1 + 110/1.1^2 = 90.9091 + 90.9091 = 181.8182
    result = dcf.present_value_of_forecast(forecast, 0.10)
    assert result == pytest.approx(181.8182, abs=1e-3)


def test_enterprise_value_dcf_full_build():
    forecast = [
        dcf.ForecastYear(year=1, fcff=100),
        dcf.ForecastYear(year=2, fcff=110),
    ]
    wacc_ = 0.10
    g = 0.04
    result = dcf.enterprise_value_dcf(forecast, wacc_, g)
    # TV = 110*1.04/(0.10-0.04) = 114.4/0.06 = 1906.6667
    # PV(TV) = 1906.6667 / 1.1^2 = 1906.6667 / 1.21 = 1575.7576
    # PV(explicit) = 181.8182 (from above)
    # EV = 181.8182 + 1575.7576 = 1757.5758
    assert result["pv_explicit"] == pytest.approx(181.8182, abs=1e-3)
    assert result["terminal_value"] == pytest.approx(1906.6667, abs=1e-3)
    assert result["pv_terminal"] == pytest.approx(1575.7576, abs=1e-3)
    assert result["enterprise_value"] == pytest.approx(1757.5758, abs=1e-3)


def test_enterprise_value_dcf_rejects_empty_forecast():
    with pytest.raises(ValueError):
        dcf.enterprise_value_dcf([], 0.10, 0.04)


# --------------------------------------------------------------------------
# Equity bridge
# --------------------------------------------------------------------------


def test_equity_value_bridge():
    # EV 1000, debt 300, cash 50 -> net debt 250 -> equity = 1000-250 = 750
    assert dcf.equity_value_bridge(1000, 300, 50) == pytest.approx(750)


def test_equity_value_bridge_with_minority_and_non_operating():
    # EV 1000, debt 300, cash 50 (net debt 250), minority 40, non-op assets 20
    # 1000 - 250 - 40 + 20 = 730
    assert dcf.equity_value_bridge(1000, 300, 50, minority_interest=40, non_operating_assets=20) == pytest.approx(730)


def test_equity_value_per_share():
    assert dcf.equity_value_per_share(750, 100) == pytest.approx(7.5)


def test_equity_value_per_share_rejects_zero_shares():
    with pytest.raises(ValueError):
        dcf.equity_value_per_share(750, 0)


# --------------------------------------------------------------------------
# Sensitivity grid
# --------------------------------------------------------------------------


def test_sensitivity_grid_shape_and_values():
    forecast = [dcf.ForecastYear(year=1, fcff=100), dcf.ForecastYear(year=2, fcff=110)]
    grid = dcf.sensitivity_grid(forecast, wacc_values=[0.09, 0.10, 0.11], terminal_growth_values=[0.03, 0.04])
    assert len(grid) == 3
    assert all(len(row) == 2 for row in grid)
    # Middle cell (wacc=0.10, g=0.04) must match the single-call result exactly
    expected = dcf.enterprise_value_dcf(forecast, 0.10, 0.04)["enterprise_value"]
    assert grid[1][1] == pytest.approx(expected)


def test_sensitivity_grid_rejects_empty_axis():
    forecast = [dcf.ForecastYear(year=1, fcff=100)]
    with pytest.raises(ValueError):
        dcf.sensitivity_grid(forecast, [], [0.04])
