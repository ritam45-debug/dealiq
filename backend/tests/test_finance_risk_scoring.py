import pytest

from app.services.finance.risk_scoring import RiskItemInput, compute_risk_score


def test_compute_risk_score_matches_hand_calculated_reference():
    # Deal value: 1,000. Three risks:
    #   Regulatory: p=0.20, impact=1,000 -> expected_loss=200, exposure=0.20 -> critical
    #   Integration: p=0.50, impact=200 -> expected_loss=100, exposure=0.10 -> critical (>=0.10)
    #   Key-customer churn: p=0.10, impact=150 -> expected_loss=15, exposure=0.015 -> medium
    # total_expected_loss = 200 + 100 + 15 = 315, total_exposure = 0.315 -> critical
    risks = [
        RiskItemInput(name="Regulatory approval delay", category="Regulatory", probability=0.20, impact_amount=1000),
        RiskItemInput(name="Integration failure", category="Operational", probability=0.50, impact_amount=200, mitigation="100-day plan"),
        RiskItemInput(name="Key customer churn", category="Commercial", probability=0.10, impact_amount=150),
    ]
    result = compute_risk_score(risks, deal_value=1000)

    assert result.total_expected_loss == pytest.approx(315.0)
    assert result.total_exposure_pct == pytest.approx(0.315)
    assert result.overall_severity == "critical"

    # Sorted descending by expected_loss.
    assert [r.name for r in result.risks] == [
        "Regulatory approval delay",
        "Integration failure",
        "Key customer churn",
    ]

    reg = result.risks[0]
    assert reg.expected_loss == pytest.approx(200.0)
    assert reg.exposure_pct == pytest.approx(0.20)
    assert reg.severity == "critical"

    integ = result.risks[1]
    assert integ.expected_loss == pytest.approx(100.0)
    assert integ.exposure_pct == pytest.approx(0.10)
    assert integ.severity == "critical"
    assert integ.mitigation == "100-day plan"

    churn = result.risks[2]
    assert churn.expected_loss == pytest.approx(15.0)
    assert churn.exposure_pct == pytest.approx(0.015)
    assert churn.severity == "medium"


def test_compute_risk_score_severity_bands():
    # Single risk per case, deal_value=1000, so exposure_pct == impact*probability/1000.
    def exposure_severity(probability, impact_amount):
        result = compute_risk_score(
            [RiskItemInput(name="x", category="Other", probability=probability, impact_amount=impact_amount)],
            deal_value=1000,
        )
        return result.risks[0].severity

    assert exposure_severity(1.0, 5) == "low"       # 0.005
    assert exposure_severity(1.0, 10) == "medium"    # 0.01
    assert exposure_severity(1.0, 49) == "medium"    # 0.049
    assert exposure_severity(1.0, 50) == "high"      # 0.05
    assert exposure_severity(1.0, 99) == "high"      # 0.099
    assert exposure_severity(1.0, 100) == "critical"  # 0.10


@pytest.mark.parametrize(
    "kwargs,match",
    [
        ({"risks": [], "deal_value": 1000}, "non-empty"),
        ({"risks": [RiskItemInput(name="x", category="Other", probability=0.5, impact_amount=10)], "deal_value": 0}, "deal_value"),
        ({"risks": [RiskItemInput(name="x", category="Other", probability=0.5, impact_amount=10)], "deal_value": -5}, "deal_value"),
        ({"risks": [RiskItemInput(name="x", category="Other", probability=1.5, impact_amount=10)], "deal_value": 1000}, "probability"),
        ({"risks": [RiskItemInput(name="x", category="Other", probability=-0.1, impact_amount=10)], "deal_value": 1000}, "probability"),
        ({"risks": [RiskItemInput(name="x", category="Other", probability=0.5, impact_amount=-10)], "deal_value": 1000}, "impact_amount"),
        ({"risks": [RiskItemInput(name="  ", category="Other", probability=0.5, impact_amount=10)], "deal_value": 1000}, "name"),
    ],
)
def test_compute_risk_score_rejects_bad_inputs(kwargs, match):
    with pytest.raises(ValueError, match=match):
        compute_risk_score(**kwargs)
