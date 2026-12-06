"""Unit tests for app.services.finance.comps — expected values hand-calculated."""

import pytest

from app.services.finance import comps


# --------------------------------------------------------------------------
# Multiples
# --------------------------------------------------------------------------


def test_multiple_from_ev():
    assert comps.multiple_from_ev(2000, 200) == pytest.approx(10.0)


def test_multiple_from_ev_rejects_nonpositive_metric():
    with pytest.raises(ValueError):
        comps.multiple_from_ev(2000, 0)


def test_price_to_earnings():
    assert comps.price_to_earnings(5000, 250) == pytest.approx(20.0)


def test_price_to_earnings_rejects_nonpositive_profit():
    with pytest.raises(ValueError):
        comps.price_to_earnings(5000, -10)


def test_peer_summary_multiple_median():
    peers = [comps.PeerMultiple("A", 8.0), comps.PeerMultiple("B", 10.0), comps.PeerMultiple("C", 12.0)]
    assert comps.peer_summary_multiple(peers, method="median") == pytest.approx(10.0)


def test_peer_summary_multiple_mean():
    peers = [comps.PeerMultiple("A", 8.0), comps.PeerMultiple("B", 10.0), comps.PeerMultiple("C", 12.0)]
    assert comps.peer_summary_multiple(peers, method="mean") == pytest.approx(10.0)


def test_peer_summary_multiple_rejects_empty():
    with pytest.raises(ValueError):
        comps.peer_summary_multiple([])


def test_peer_summary_multiple_rejects_unknown_method():
    with pytest.raises(ValueError):
        comps.peer_summary_multiple([comps.PeerMultiple("A", 8.0)], method="mode")


def test_implied_enterprise_value():
    # 9.1x * 141 cr (EBITDA) = 1283.1
    assert comps.implied_enterprise_value(9.1, 141) == pytest.approx(1283.1)


def test_implied_enterprise_value_rejects_nonpositive_metric():
    with pytest.raises(ValueError):
        comps.implied_enterprise_value(9.1, 0)


# --------------------------------------------------------------------------
# CCA / precedent ranges
# --------------------------------------------------------------------------


def test_valuation_range_rejects_out_of_order_bounds():
    with pytest.raises(ValueError):
        comps.ValuationRange(method="x", low=100, mid=50, high=200)


def test_cca_range():
    # Peers: 8x, 10x, 12x -> median 10x. Target EBITDA 141.
    # mid = 10*141=1410; low = 9*141=1269; high=11*141=1551 (spread=0.10)
    peers = [comps.PeerMultiple("A", 8.0), comps.PeerMultiple("B", 10.0), comps.PeerMultiple("C", 12.0)]
    result = comps.cca_range(peers, target_metric_value=141, spread=0.10)
    assert result.method == "Comparable Companies"
    assert result.low == pytest.approx(1269.0)
    assert result.mid == pytest.approx(1410.0)
    assert result.high == pytest.approx(1551.0)


def test_cca_range_rejects_bad_spread():
    peers = [comps.PeerMultiple("A", 10.0)]
    with pytest.raises(ValueError):
        comps.cca_range(peers, 100, spread=1.0)


def test_precedent_transactions_range():
    deals = [comps.PeerMultiple("Deal1", 9.0), comps.PeerMultiple("Deal2", 7.5)]
    # median of [9.0, 7.5] = 8.25; target metric 500
    # mid = 8.25*500=4125; low=7.425*500=3712.5; high=9.075*500=4537.5
    result = comps.precedent_transactions_range(deals, target_metric_value=500, spread=0.10)
    assert result.method == "Precedent Transactions"
    assert result.mid == pytest.approx(4125.0)
    assert result.low == pytest.approx(3712.5)
    assert result.high == pytest.approx(4537.5)


def test_dcf_range_wraps_values():
    result = comps.dcf_range(900, 1000, 1150)
    assert result.method == "DCF"
    assert (result.low, result.mid, result.high) == (900, 1000, 1150)


def test_football_field_orders_by_low():
    ranges = [
        comps.dcf_range(900, 1000, 1150),
        comps.ValuationRange(method="CCA", low=800, mid=950, high=1100),
        comps.ValuationRange(method="Precedent", low=1000, mid=1100, high=1300),
    ]
    ordered = comps.football_field(ranges)
    assert [r.method for r in ordered] == ["CCA", "DCF", "Precedent"]


def test_football_field_rejects_empty():
    with pytest.raises(ValueError):
        comps.football_field([])
