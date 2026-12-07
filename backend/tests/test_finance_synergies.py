import pytest

from app.services.finance.synergies import SynergyScenario, compute_synergy_pv, compute_synergy_scenarios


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


def test_compute_synergy_pv_with_integration_costs_matches_hand_calculation():
    # Same run-rate/ramp/tax/discount as the first test above (pretax 60/120,
    # after-tax 45/90), plus integration costs of 40 (year 1) and 10 (year 2).
    # Year 1: integration after-tax = 40*0.75=30, net after-tax = 45-30=15, PV = 15/1.1=13.636364
    # Year 2: integration after-tax = 10*0.75=7.5, net after-tax = 90-7.5=82.5, PV = 82.5/1.21=68.181818
    result = compute_synergy_pv(
        cost_synergies_annual=100,
        revenue_synergies_annual=50,
        revenue_synergy_margin=0.4,
        ramp_schedule=[0.5, 1.0],
        tax_rate=0.25,
        discount_rate=0.10,
        integration_costs=[40, 10],
    )
    assert result.years[0].integration_cost_after_tax == pytest.approx(30.0)
    assert result.years[0].net_after_tax == pytest.approx(15.0)
    assert result.years[0].present_value == pytest.approx(13.636364, rel=1e-5)
    assert result.years[1].integration_cost_after_tax == pytest.approx(7.5)
    assert result.years[1].net_after_tax == pytest.approx(82.5)
    assert result.years[1].present_value == pytest.approx(68.181818, rel=1e-5)
    assert result.total_integration_cost_after_tax == pytest.approx(37.5)
    assert result.net_after_tax_undiscounted == pytest.approx(97.5)
    assert result.present_value == pytest.approx(13.636364 + 68.181818, rel=1e-5)


def test_compute_synergy_pv_integration_costs_wrong_length_rejected():
    with pytest.raises(ValueError, match="integration_costs"):
        compute_synergy_pv(
            cost_synergies_annual=10, revenue_synergies_annual=0, revenue_synergy_margin=0,
            ramp_schedule=[1.0, 1.0], tax_rate=0.1, discount_rate=0.1, integration_costs=[5],
        )


def test_compute_synergy_pv_negative_integration_cost_rejected():
    with pytest.raises(ValueError, match="integration_costs"):
        compute_synergy_pv(
            cost_synergies_annual=10, revenue_synergies_annual=0, revenue_synergy_margin=0,
            ramp_schedule=[1.0], tax_rate=0.1, discount_rate=0.1, integration_costs=[-5],
        )


def test_compute_synergy_scenarios_runs_each_independently():
    scenarios = [
        SynergyScenario(
            name="Conservative", cost_synergies_annual=50, revenue_synergies_annual=0,
            revenue_synergy_margin=0, ramp_schedule=[1.0], tax_rate=0.25, discount_rate=0.10,
        ),
        SynergyScenario(
            name="Base", cost_synergies_annual=100, revenue_synergies_annual=50,
            revenue_synergy_margin=0.4, ramp_schedule=[0.5, 1.0], tax_rate=0.25, discount_rate=0.10,
        ),
    ]
    results = compute_synergy_scenarios(scenarios)
    assert [r.name for r in results] == ["Conservative", "Base"]
    assert results[0].result.present_value == pytest.approx((50 * 0.75) / 1.10)
    assert results[1].result.present_value == pytest.approx(40.909091 + 74.380165, rel=1e-5)


def test_compute_synergy_scenarios_rejects_empty_list():
    with pytest.raises(ValueError, match="non-empty"):
        compute_synergy_scenarios([])


def test_compute_synergy_scenarios_rejects_duplicate_names():
    s = SynergyScenario(
        name="Base", cost_synergies_annual=10, revenue_synergies_annual=0,
        revenue_synergy_margin=0, ramp_schedule=[1.0], tax_rate=0.1, discount_rate=0.1,
    )
    with pytest.raises(ValueError, match="duplicate"):
        compute_synergy_scenarios([s, s])


def test_compute_synergy_scenarios_bad_scenario_names_the_scenario():
    bad = SynergyScenario(
        name="Aggressive", cost_synergies_annual=-10, revenue_synergies_annual=0,
        revenue_synergy_margin=0, ramp_schedule=[1.0], tax_rate=0.1, discount_rate=0.1,
    )
    with pytest.raises(ValueError, match="Aggressive"):
        compute_synergy_scenarios([bad])
