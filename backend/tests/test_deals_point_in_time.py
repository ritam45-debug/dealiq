import json
from datetime import date

import pytest

from app.models.provenance import ProvenanceClass
from app.repositories.seed_store import SeedStore, get_store
from app.services.deals import DealNotFound, build_deal_view

DEAL = "tcpl-capital-foods-2024"


def test_deal_date_view_excludes_future_information():
    view = build_deal_view(get_store(), DEAL)
    assert view.as_of == date(2024, 1, 12)
    assert view.is_deal_date_view
    assert all(o.published_on <= view.as_of for o in view.observations)
    assert all(s.published_on <= view.as_of for s in view.sources)
    # completion (Feb 2024) and the Sep 2026 tranche must not be visible
    assert [e.event_type for e in view.events] == ["announcement"]
    assert "acquirer_stake_held" not in {o.metric for o in view.observations}
    assert view.excluded_after_as_of > 0


def test_deal_date_payload_has_no_future_dates_anywhere():
    """Every information-timing date anywhere in the response (incl. nested objects)
    must be on or before as_of. period_end is excluded: a disclosed FY24 *estimate*
    legitimately describes a period ending after the announcement."""
    import re

    view = build_deal_view(get_store(), DEAL)
    payload = view.model_dump_json()
    timing = re.findall(r'"(?:published_on|event_date|announced_on)":"(\d{4}-\d{2}-\d{2})"', payload)
    assert timing, "expected timing fields in payload"
    assert all(date.fromisoformat(d) <= view.as_of for d in timing)


def test_post_acquisition_view_includes_later_disclosures():
    view = build_deal_view(get_store(), DEAL, as_of=date(2026, 12, 6))
    assert not view.is_deal_date_view
    assert {e.event_type for e in view.events} == {"announcement", "completion", "tranche"}
    stake = next(o for o in view.observations if o.metric == "acquirer_stake_held")
    assert stake.value == 80


def test_calculated_metrics_have_lineage_and_correct_values():
    view = build_deal_view(get_store(), DEAL)
    by_metric = {c.metric: c for c in view.calculated if c.metric == "ev_to_revenue_trailing"}
    ev_rev = by_metric["ev_to_revenue_trailing"]
    assert ev_rev.provenance is ProvenanceClass.CALCULATED
    assert ev_rev.value == pytest.approx(7.2289, abs=1e-4)
    assert set(ev_rev.inputs) == {"obs-cf-ev-100", "obs-cf-rev-fy23"}
    growth = sorted(c.value for c in view.calculated if c.metric == "revenue_yoy_growth")
    assert growth == pytest.approx([-13.8743, 22.8666], abs=1e-3)


def test_calculated_metrics_never_mix_two_companies():
    """Revenue, EBITDA, etc. from the acquirer (TCPL) and the target (Capital
    Foods) must never be paired against each other just because they sort
    next to each other by period_end (both companies have 31 March FY-ends).
    """
    view = build_deal_view(get_store(), DEAL, as_of=date(2026, 12, 6))
    for cm in view.calculated:
        obs_by_id = {o.id: o for o in view.observations}
        companies = {obs_by_id[input_id].company_id for input_id in cm.inputs if input_id in obs_by_id}
        assert len(companies) == 1, f"{cm.metric} ({cm.label}) mixed inputs from {companies}"


def test_ebitda_margin_calculated_for_tcpl_fy24():
    view = build_deal_view(get_store(), DEAL, as_of=date(2026, 12, 6))
    margins = {c.label: c for c in view.calculated if c.metric == "ebitda_margin_calculated"}
    tcpl_margin = margins["EBITDA margin (FY2023-24)"]
    assert tcpl_margin.provenance is ProvenanceClass.CALCULATED
    # 2323 / 15206 * 100 = 15.2769...
    assert tcpl_margin.value == pytest.approx(15.2769, abs=1e-3)
    assert set(tcpl_margin.inputs) == {"obs-tcpl-ebitda-fy24", "obs-tcpl-revenue-fy24"}


def test_ev_to_revenue_only_attributed_to_the_company_that_owns_the_ev():
    """Capital Foods is the only party with a deal_enterprise_value_100pct
    observation; EV/Revenue must not also be computed against TCPL's revenue."""
    view = build_deal_view(get_store(), DEAL, as_of=date(2026, 12, 6))
    ev_metrics = [c for c in view.calculated if c.metric == "ev_to_revenue_trailing"]
    assert len(ev_metrics) == 1
    assert "obs-cf-ev-100" in ev_metrics[0].inputs


def test_liquidity_ratios_computed_for_tcpl_fy24():
    view = build_deal_view(get_store(), DEAL, as_of=date(2026, 12, 6))
    by_metric = {c.metric: c for c in view.calculated if c.label.endswith("(FY2023-24)")}
    # current assets 7426.63 / current liabilities 6191.09 = 1.19958...
    assert by_metric["current_ratio"].value == pytest.approx(1.1996, abs=1e-4)
    assert by_metric["current_ratio"].provenance is ProvenanceClass.CALCULATED
    assert set(by_metric["current_ratio"].inputs) == {"obs-tcpl-current-assets-fy24", "obs-tcpl-current-liabilities-fy24"}
    # (7426.63 - 2769.35) / 6191.09 = 0.75230...
    assert by_metric["quick_ratio"].value == pytest.approx(0.7523, abs=1e-4)
    # 2319.83 / 6191.09 = 0.37469...
    assert by_metric["cash_ratio"].value == pytest.approx(0.3747, abs=1e-4)


def test_leverage_ratios_computed_for_tcpl_fy24():
    view = build_deal_view(get_store(), DEAL, as_of=date(2026, 12, 6))
    by_metric = {c.metric: c for c in view.calculated if c.label.endswith("(FY2023-24)")}
    # 2953.85 / 17436.13 = 0.16943...
    assert by_metric["debt_to_equity"].value == pytest.approx(0.1694, abs=1e-4)
    # 2953.85 / 28020.94 = 0.10541...
    assert by_metric["debt_to_assets"].value == pytest.approx(0.1054, abs=1e-4)
    # (2953.85 - 2319.83) / 2323 = 0.27295...
    assert by_metric["net_debt_to_ebitda"].value == pytest.approx(0.2729, abs=1e-4)
    assert set(by_metric["net_debt_to_ebitda"].inputs) == {
        "obs-tcpl-total-debt-fy24",
        "obs-tcpl-cash-fy24",
        "obs-tcpl-ebitda-fy24",
    }


def test_efficiency_ratios_computed_for_tcpl_fy24():
    view = build_deal_view(get_store(), DEAL, as_of=date(2026, 12, 6))
    by_metric = {c.metric: c for c in view.calculated if c.label.endswith("(FY2023-24)")}
    # 15206 / 28020.94 = 0.54270...
    assert by_metric["asset_turnover"].value == pytest.approx(0.5427, abs=1e-4)
    # 896.75 / 15206 * 365 = 21.53...
    assert by_metric["receivable_days"].value == pytest.approx(21.53, abs=1e-2)


def test_balance_sheet_ratios_never_mix_two_companies():
    view = build_deal_view(get_store(), DEAL, as_of=date(2026, 12, 6))
    for metric in ("current_ratio", "quick_ratio", "cash_ratio", "debt_to_equity", "debt_to_assets", "net_debt_to_ebitda", "asset_turnover", "receivable_days"):
        cms = [c for c in view.calculated if c.metric == metric]
        obs_by_id = {o.id: o for o in view.observations}
        for cm in cms:
            companies = {obs_by_id[i].company_id for i in cm.inputs if i in obs_by_id}
            assert len(companies) == 1, f"{metric} mixed inputs from {companies}"
            assert next(iter(companies)) == "tcpl"


def test_unknown_deal_raises():
    with pytest.raises(DealNotFound):
        build_deal_view(get_store(), "nope")


def _write(tmp_path, payload):
    (tmp_path / "x.json").write_text(json.dumps(payload))
    return tmp_path


BASE_SOURCE = {
    "id": "s1", "title": "t", "publisher": "p", "url": "https://example.com/a",
    "tier": 4, "published_on": "2024-01-01", "retrieved_on": "2024-01-02",
}
BASE_COMPANY = {"id": "c1", "legal_name": "C", "short_name": "C", "company_type": "private", "country": "IN"}
BASE_OBS = {
    "id": "o1", "company_id": "c1", "metric": "m", "label": "l", "value": 1, "unit": "crore",
    "period": "FY", "basis": "standalone", "provenance": "REPORTED", "source_id": "s1",
    "published_on": "2024-01-01",
}


def test_integrity_rejects_verified_claim_from_secondary_source(tmp_path):
    obs = {**BASE_OBS, "provenance": "VERIFIED"}
    with pytest.raises(ValueError, match="VERIFIED"):
        SeedStore(_write(tmp_path, {"sources": [BASE_SOURCE], "companies": [BASE_COMPANY], "observations": [obs]}))


def test_integrity_rejects_unsourced_observation(tmp_path):
    obs = {**BASE_OBS, "source_id": "missing"}
    with pytest.raises(ValueError, match="unknown source"):
        SeedStore(_write(tmp_path, {"sources": [BASE_SOURCE], "companies": [BASE_COMPANY], "observations": [obs]}))


def test_integrity_accepts_reported_from_secondary(tmp_path):
    store = SeedStore(_write(tmp_path, {"sources": [BASE_SOURCE], "companies": [BASE_COMPANY], "observations": [BASE_OBS]}))
    assert len(store.observations) == 1
