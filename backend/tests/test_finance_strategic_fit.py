import pytest

from app.services.finance.strategic_fit import compute_weighted_fit_score, proximity_score


def test_compute_weighted_fit_score_matches_hand_calculation():
    scores = {"sector": 1.0, "revenue": 0.5, "margin": 0.8, "geography": 1.0}
    weights = {"sector": 0.25, "revenue": 0.25, "margin": 0.25, "geography": 0.25}
    # (1.0 + 0.5 + 0.8 + 1.0) * 0.25 * 100 = 82.5
    assert compute_weighted_fit_score(scores, weights) == pytest.approx(82.5)


def test_compute_weighted_fit_score_unequal_weights():
    scores = {"sector": 1.0, "revenue": 0.0}
    weights = {"sector": 0.7, "revenue": 0.3}
    assert compute_weighted_fit_score(scores, weights) == pytest.approx(70.0)


def test_compute_weighted_fit_score_rejects_empty_scores():
    with pytest.raises(ValueError, match="non-empty"):
        compute_weighted_fit_score({}, {})


def test_compute_weighted_fit_score_rejects_mismatched_keys():
    with pytest.raises(ValueError, match="same keys"):
        compute_weighted_fit_score({"a": 1.0}, {"b": 1.0})


@pytest.mark.parametrize("bad_score", [-0.1, 1.1])
def test_compute_weighted_fit_score_rejects_out_of_range_score(bad_score):
    with pytest.raises(ValueError, match="within \\[0, 1\\]"):
        compute_weighted_fit_score({"a": bad_score}, {"a": 1.0})


def test_compute_weighted_fit_score_rejects_negative_weight():
    with pytest.raises(ValueError, match="non-negative"):
        compute_weighted_fit_score({"a": 0.5, "b": 0.5}, {"a": -0.5, "b": 1.5})


def test_compute_weighted_fit_score_rejects_weights_not_summing_to_one():
    with pytest.raises(ValueError, match="sum to 1"):
        compute_weighted_fit_score({"a": 0.5, "b": 0.5}, {"a": 0.5, "b": 0.3})


def test_proximity_score_within_band_is_one():
    assert proximity_score(500, floor=100, ceiling=1000) == pytest.approx(1.0)


def test_proximity_score_below_floor_both_bounds():
    # floor=100, ceiling=1000 -> band_width=900; value=0 -> shortfall=100 -> 1 - 100/900
    assert proximity_score(0, floor=100, ceiling=1000) == pytest.approx(1 - 100 / 900)


def test_proximity_score_above_ceiling_both_bounds():
    # band_width=900; value=1200 -> excess=200 -> 1 - 200/900
    assert proximity_score(1200, floor=100, ceiling=1000) == pytest.approx(1 - 200 / 900)


def test_proximity_score_below_floor_only():
    # floor=500 only -> band_width=floor=500; value=250 -> shortfall=250 -> 1-250/500=0.5
    assert proximity_score(250, floor=500) == pytest.approx(0.5)
    # value=0 -> shortfall=500 -> score 0
    assert proximity_score(0, floor=500) == pytest.approx(0.0)


def test_proximity_score_above_ceiling_only():
    # ceiling=1000 only -> band_width=ceiling=1000; value=1500 -> excess=500 -> 0.5
    assert proximity_score(1500, ceiling=1000) == pytest.approx(0.5)


def test_proximity_score_tolerance_extends_the_band():
    # floor=100, tolerance=10 -> effective floor 90; value=95 is within -> 1.0
    assert proximity_score(95, floor=100, tolerance=10) == pytest.approx(1.0)


def test_proximity_score_rejects_no_bounds():
    with pytest.raises(ValueError, match="floor or ceiling"):
        proximity_score(100)


def test_proximity_score_rejects_floor_greater_than_ceiling():
    with pytest.raises(ValueError, match="floor cannot be greater"):
        proximity_score(100, floor=1000, ceiling=100)


def test_proximity_score_rejects_negative_tolerance():
    with pytest.raises(ValueError, match="tolerance"):
        proximity_score(100, floor=50, tolerance=-1)
