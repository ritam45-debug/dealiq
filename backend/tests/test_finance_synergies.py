import pytest

from app.services.finance.synergies import compute_synergy_pv


def test_compute_synergy_pv_matches_hand_calculation():
    # Cost synergies 100/yr, revenue synergies 50/yr at 40% margin = 20/yr contribution.
    # Pretax run-rate = 120/yr. Ramp: [0.5, 1.0]. Tax 25%. Discount 10%.
    # Year 1: pretax = 60, after-tax = 45, DF = 1/1.1 = 0.909090..., PV = 40.90909...
    # Year 2: pretax = 120, after-tax = 90, DF = 1/1.21 = 0.826446..., PV = 74.38016...
    result = compute_synergy_pv(
        cost_synergies_annual=100,
        revenue_synergies_annual=50,
        revenue_synergy_margin=0.4,
        ramp_schedule=[0.5, 1.0],
        tax_rate=0.25,
        discount_rate=0.10,
    )
    assert result.years[0].pretax_synergies == pytest.approx(60)
    assert result.years[0].after_tax_synergies == pytest.approx(45)
    assert result.years[0].present_value == pytest.approx(40.909091, rel=1e-5)
    assert result.years[1].pretax_synergies == pytest.approx(120)
    assert result.years[1].after_tax_synergies == pytest.approx(90)
    assert result.years[1].present_value == pytest.approx(74.380165, rel=1e-5)
    assert result.total_after_tax_undiscounted == pytest.approx(135)
    assert result.present_value == pytest.approx(40.909091 + 74.380165, rel=1e-5)


def test_compute_synergy_pv_zero_revenue_synergies_is_pure_cost_case():
    result = compute_synergy_pv(
        cost_synergies_annual=10,
        revenue_synergies_annual=0,
        revenue_synergy_margin=0,
        ramp_schedule=[1.0],
        tax_rate=0.0,
        discount_rate=0.05,
    )
    assert result.present_value == pytest.approx(10 / 1.05)


@pytest.mark.parametrize(
    "kwargs",
    [
        dict(cost_synergies_annual=-1, revenue_synergies_annual=0, revenue_synergy_margin=0, ramp_schedule=[1.0], tax_rate=0.1, discount_rate=0.1),
        dict(cost_synergies_annual=0, revenue_synergies_annual=-1, revenue_synergy_margin=0, ramp_schedule=[1.0], tax_rate=0.1, discount_rate=0.1),
        dict(cost_synergies_annual=0, revenue_synergies_annual=0, revenue_synergy_margin=1.5, ramp_schedule=[1.0], tax_rate=0.1, discount_rate=0.1),
        dict(cost_synergies_annual=0, revenue_synergies_annual=0, revenue_synergy_margin=0, ramp_schedule=[], tax_rate=0.1, discount_rate=0.1),
        dict(cost_synergies_annual=0, revenue_synergies_annual=0, revenue_synergy_margin=0, ramp_schedule=[-0.1], tax_rate=0.1, discount_rate=0.1),
        dict(cost_synergies_annual=0, revenue_synergies_annual=0, revenue_synergy_margin=0, ramp_schedule=[1.0], tax_rate=1.0, discount_rate=0.1),
        dict(cost_synergies_annual=0, revenue_synergies_annual=0, revenue_synergy_margin=0, ramp_schedule=[1.0], tax_rate=0.1, discount_rate=0),
    ],
)
def test_compute_synergy_pv_rejects_meaningless_inputs(kwargs):
    with pytest.raises(ValueError):
        compute_synergy_pv(**kwargs)
