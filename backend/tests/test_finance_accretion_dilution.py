import pytest

from app.services.finance.accretion_dilution import compute_accretion_dilution


def test_compute_accretion_dilution_matches_hand_calculation():
    # Acquirer NI 1000, 500 shares -> standalone EPS = 2.0.
    # Target NI 100. Cash consideration 800 financed at 8% pretax, tax 25%:
    #   pretax financing cost = 64, after-tax = 48.
    # Pretax synergies 40/yr, after-tax = 30.
    # Pro forma NI = 1000 + 100 + 30 - 48 = 1082.
    # No new shares issued -> pro forma shares = 500.
    # Pro forma EPS = 1082/500 = 2.164.
    # Accretion = (2.164 - 2.0)/2.0 = 0.082 (8.2% accretive).
    result = compute_accretion_dilution(
        acquirer_net_income=1000,
        acquirer_shares_outstanding=500,
        target_net_income=100,
        cash_consideration=800,
        new_shares_issued=0,
        financing_rate=0.08,
        tax_rate=0.25,
        pretax_synergies_annual=40,
    )
    assert result.standalone_eps == pytest.approx(2.0)
    assert result.incremental_financing_cost_after_tax == pytest.approx(48)
    assert result.after_tax_synergies == pytest.approx(30)
    assert result.pro_forma_net_income == pytest.approx(1082)
    assert result.pro_forma_shares_outstanding == pytest.approx(500)
    assert result.pro_forma_eps == pytest.approx(2.164)
    assert result.accretion_dilution_pct == pytest.approx(0.082)


def test_compute_accretion_dilution_dilutive_with_new_shares():
    # All-stock deal: issuing shares with no synergies dilutes EPS.
    # Acquirer NI 1000, 500 shares -> EPS 2.0. Target NI 50.
    # 200 new shares issued, no cash consideration, no synergies.
    # Pro forma NI = 1050, pro forma shares = 700 -> EPS = 1.5 -> dilutive.
    result = compute_accretion_dilution(
        acquirer_net_income=1000,
        acquirer_shares_outstanding=500,
        target_net_income=50,
        cash_consideration=0,
        new_shares_issued=200,
        financing_rate=0.0,
        tax_rate=0.25,
    )
    assert result.pro_forma_eps == pytest.approx(1.5)
    assert result.accretion_dilution_pct < 0
    assert result.accretion_dilution_pct == pytest.approx((1.5 - 2.0) / 2.0)


@pytest.mark.parametrize(
    "kwargs",
    [
        dict(acquirer_net_income=0, acquirer_shares_outstanding=500, target_net_income=0, cash_consideration=0, new_shares_issued=0, financing_rate=0, tax_rate=0.1),
        dict(acquirer_net_income=100, acquirer_shares_outstanding=0, target_net_income=0, cash_consideration=0, new_shares_issued=0, financing_rate=0, tax_rate=0.1),
        dict(acquirer_net_income=100, acquirer_shares_outstanding=500, target_net_income=0, cash_consideration=-1, new_shares_issued=0, financing_rate=0, tax_rate=0.1),
        dict(acquirer_net_income=100, acquirer_shares_outstanding=500, target_net_income=0, cash_consideration=0, new_shares_issued=-1, financing_rate=0, tax_rate=0.1),
        dict(acquirer_net_income=100, acquirer_shares_outstanding=500, target_net_income=0, cash_consideration=0, new_shares_issued=0, financing_rate=-0.1, tax_rate=0.1),
        dict(acquirer_net_income=100, acquirer_shares_outstanding=500, target_net_income=0, cash_consideration=0, new_shares_issued=0, financing_rate=0, tax_rate=1.0),
        dict(acquirer_net_income=100, acquirer_shares_outstanding=500, target_net_income=0, cash_consideration=0, new_shares_issued=0, financing_rate=0, tax_rate=0.1, pretax_synergies_annual=-1),
    ],
)
def test_compute_accretion_dilution_rejects_meaningless_inputs(kwargs):
    with pytest.raises(ValueError):
        compute_accretion_dilution(**kwargs)
