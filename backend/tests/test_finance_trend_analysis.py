import pytest

from app.services.finance.trend_analysis import (
    MetricSeries,
    RatioBound,
    detect_ratio_threshold_anomalies,
    detect_yoy_anomalies,
    linear_trend_forecast,
)


# --------------------------------------------------------------------------
# YoY anomaly detection
# --------------------------------------------------------------------------


def test_detect_yoy_anomalies_flags_swing_above_threshold():
    # Revenue: 100 -> 110 (+10%, under 30% threshold) -> 170 (+54.5%, over)
    series = [MetricSeries(metric="revenue", periods=["FY23", "FY24", "FY25"], values=[100.0, 110.0, 170.0])]
    flags = detect_yoy_anomalies(series, threshold=0.30)
    assert len(flags) == 1
    f = flags[0]
    assert f.metric == "revenue"
    assert f.kind == "yoy_growth"
    assert f.period_label == "FY25"
    assert f.reference_value == 110.0
    assert f.deviation == pytest.approx(170.0 / 110.0 - 1.0)
    assert f.deviation == pytest.approx(0.545454545, rel=1e-6)
    # 0.545 is less than 2x threshold (0.60), so moderate not severe
    assert f.severity == "moderate"


def test_detect_yoy_anomalies_severe_when_at_least_double_threshold():
    # +80% growth vs 30% threshold -> 0.80 >= 2*0.30 -> severe
    series = [MetricSeries(metric="ebitda", periods=["FY23", "FY24"], values=[100.0, 180.0])]
    flags = detect_yoy_anomalies(series, threshold=0.30)
    assert len(flags) == 1
    assert flags[0].severity == "severe"


def test_detect_yoy_anomalies_no_flag_under_threshold():
    series = [MetricSeries(metric="revenue", periods=["FY23", "FY24"], values=[100.0, 115.0])]
    assert detect_yoy_anomalies(series, threshold=0.30) == []


def test_detect_yoy_anomalies_skips_nonpositive_prior_period():
    series = [MetricSeries(metric="net_profit", periods=["FY23", "FY24"], values=[-50.0, 20.0])]
    # Prior period is negative -> growth undefined -> skipped, not an error
    assert detect_yoy_anomalies(series, threshold=0.30) == []


def test_detect_yoy_anomalies_multiple_metrics_independent():
    series = [
        MetricSeries(metric="revenue", periods=["FY23", "FY24"], values=[100.0, 200.0]),  # +100% severe
        MetricSeries(metric="margin", periods=["FY23", "FY24"], values=[10.0, 10.5]),  # +5% no flag
    ]
    flags = detect_yoy_anomalies(series, threshold=0.30)
    assert len(flags) == 1
    assert flags[0].metric == "revenue"


def test_detect_yoy_anomalies_empty_series_rejected():
    with pytest.raises(ValueError):
        detect_yoy_anomalies([], threshold=0.30)


def test_detect_yoy_anomalies_all_series_too_short_rejected():
    with pytest.raises(ValueError):
        detect_yoy_anomalies([MetricSeries(metric="revenue", periods=["FY24"], values=[100.0])], threshold=0.30)


def test_detect_yoy_anomalies_mismatched_lengths_rejected():
    with pytest.raises(ValueError):
        detect_yoy_anomalies(
            [MetricSeries(metric="revenue", periods=["FY23", "FY24"], values=[100.0])], threshold=0.30
        )


def test_detect_yoy_anomalies_nonpositive_threshold_rejected():
    series = [MetricSeries(metric="revenue", periods=["FY23", "FY24"], values=[100.0, 200.0])]
    with pytest.raises(ValueError):
        detect_yoy_anomalies(series, threshold=0.0)


# --------------------------------------------------------------------------
# Ratio-threshold anomaly detection
# --------------------------------------------------------------------------


def test_detect_ratio_threshold_anomalies_flags_breach_below_floor():
    ratios = {"current_ratio": 0.8}
    bounds = {"current_ratio": RatioBound(floor=1.0)}
    flags = detect_ratio_threshold_anomalies(ratios, bounds)
    assert len(flags) == 1
    f = flags[0]
    assert f.metric == "current_ratio"
    assert f.kind == "ratio_threshold"
    assert f.reference_value == 1.0
    assert f.deviation == pytest.approx(-0.2)


def test_detect_ratio_threshold_anomalies_flags_breach_above_ceiling():
    ratios = {"net_debt_to_ebitda": 5.5}
    bounds = {"net_debt_to_ebitda": RatioBound(ceiling=4.0)}
    flags = detect_ratio_threshold_anomalies(ratios, bounds)
    assert len(flags) == 1
    assert flags[0].deviation == pytest.approx(1.5)
    # span = ceiling only = 4.0; abs(deviation)=1.5 < 2*4.0 -> moderate
    assert flags[0].severity == "moderate"


def test_detect_ratio_threshold_anomalies_within_band_not_flagged():
    ratios = {"current_ratio": 1.5}
    bounds = {"current_ratio": RatioBound(floor=1.0, ceiling=2.0)}
    assert detect_ratio_threshold_anomalies(ratios, bounds) == []


def test_detect_ratio_threshold_anomalies_ignores_ratio_with_no_bound():
    ratios = {"current_ratio": 0.5, "unbounded_metric": 999.0}
    bounds = {"current_ratio": RatioBound(floor=1.0)}
    flags = detect_ratio_threshold_anomalies(ratios, bounds)
    assert len(flags) == 1
    assert flags[0].metric == "current_ratio"


def test_detect_ratio_threshold_anomalies_empty_ratios_rejected():
    with pytest.raises(ValueError):
        detect_ratio_threshold_anomalies({}, {})


def test_detect_ratio_threshold_anomalies_bound_with_no_floor_or_ceiling_rejected():
    with pytest.raises(ValueError):
        detect_ratio_threshold_anomalies({"x": 1.0}, {"x": RatioBound()})


def test_detect_ratio_threshold_anomalies_floor_above_ceiling_rejected():
    with pytest.raises(ValueError):
        detect_ratio_threshold_anomalies({"x": 1.0}, {"x": RatioBound(floor=5.0, ceiling=1.0)})


# --------------------------------------------------------------------------
# Linear-trend forecasting
# --------------------------------------------------------------------------


def test_linear_trend_forecast_matches_hand_calculated_perfect_line():
    # Perfectly linear: 100, 110, 120, 130 -> slope=10, intercept=100
    result = linear_trend_forecast([100.0, 110.0, 120.0, 130.0], periods_ahead=2)
    assert result.slope == pytest.approx(10.0)
    assert result.intercept == pytest.approx(100.0)
    assert result.r_squared == pytest.approx(1.0)
    # x=4 -> 100+10*4=140; x=5 -> 150
    assert result.forecasted_values == pytest.approx([140.0, 150.0])


def test_linear_trend_forecast_matches_hand_calculated_noisy_series():
    # x: 0,1,2,3  y: 10, 12, 11, 15
    # mean_x=1.5, mean_y=12.0
    # ss_xy = (-1.5*-2)+(-0.5*0)+(0.5*-1)+(1.5*3) = 3+0-0.5+4.5 = 7.0
    # ss_xx = 2.25+0.25+0.25+2.25 = 5.0
    # slope = 7/5 = 1.4; intercept = 12 - 1.4*1.5 = 9.9
    result = linear_trend_forecast([10.0, 12.0, 11.0, 15.0], periods_ahead=1)
    assert result.slope == pytest.approx(1.4)
    assert result.intercept == pytest.approx(9.9)
    # forecast at x=4: 9.9 + 1.4*4 = 15.5
    assert result.forecasted_values == pytest.approx([15.5])


def test_linear_trend_forecast_flat_series_r_squared_is_one():
    result = linear_trend_forecast([50.0, 50.0, 50.0], periods_ahead=1)
    assert result.slope == pytest.approx(0.0)
    assert result.r_squared == pytest.approx(1.0)
    assert result.forecasted_values == pytest.approx([50.0])


def test_linear_trend_forecast_too_few_points_rejected():
    with pytest.raises(ValueError):
        linear_trend_forecast([100.0], periods_ahead=1)


def test_linear_trend_forecast_zero_periods_ahead_rejected():
    with pytest.raises(ValueError):
        linear_trend_forecast([100.0, 110.0], periods_ahead=0)
