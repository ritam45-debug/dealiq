"""Reference values computed independently by hand / calculator."""

import pytest

from app.services.finance.multiples import cagr, ev_to_revenue, yoy_growth


def test_ev_to_revenue_capital_foods_reference():
    # 5,100 / 705.5 = 7.22891566...
    assert ev_to_revenue(5100, 705.5) == pytest.approx(7.228916, abs=1e-6)


def test_yoy_growth_reference():
    assert yoy_growth(705.5, 574.2) == pytest.approx(0.228666, abs=1e-6)
    assert yoy_growth(574.2, 666.7) == pytest.approx(-0.138743, abs=1e-6)


def test_cagr_reference():
    assert cagr(121, 100, 2) == pytest.approx(0.10, abs=1e-12)


@pytest.mark.parametrize("ev,rev", [(100, 0), (100, -5), (-1, 10)])
def test_ev_to_revenue_rejects_meaningless_inputs(ev, rev):
    with pytest.raises(ValueError):
        ev_to_revenue(ev, rev)


def test_growth_rejects_non_positive_base():
    with pytest.raises(ValueError):
        yoy_growth(10, 0)
    with pytest.raises(ValueError):
        cagr(10, -1, 3)
    with pytest.raises(ValueError):
        cagr(10, 5, 0)
