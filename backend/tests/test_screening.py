"""Deal Origination screening: parser correctness + sourced ranking.

Every assertion here is checked against the real figures stored in
app/data/screening_universe_fmcg_snacks.json (sourced from the companies'
own BSE/NSE filings) — no invented numbers.
"""

import pytest

from app.repositories.seed_store import get_store
from app.services.screening import parse_mandate, run_screen


@pytest.fixture(scope="module")
def store():
    return get_store()


# --- mandate parsing -------------------------------------------------------

def test_parses_revenue_band():
    c = parse_mandate("revenue between 100 crore and 1,000 crore")
    assert c.revenue_min_crore == 100.0
    assert c.revenue_max_crore == 1000.0


def test_parses_revenue_floor_only():
    c = parse_mandate("companies with revenue above 500 cr")
    assert c.revenue_min_crore == 500.0
    assert c.revenue_max_crore is None


def test_parses_revenue_ceiling_only():
    c = parse_mandate("revenue under 2000 crore")
    assert c.revenue_max_crore == 2000.0
    assert c.revenue_min_crore is None


def test_parses_ebitda_margin_floor():
    c = parse_mandate("EBITDA margin above 10%")
    assert c.ebitda_margin_min_percent == 10.0


def test_parses_positive_profitability_phrase():
    assert parse_mandate("looking for a profitable target").require_positive_profitability
    assert parse_mandate("must have positive EBITDA").require_positive_profitability
    assert not parse_mandate("revenue above 500 crore").require_positive_profitability


def test_parses_geography():
    c = parse_mandate("Indian snacks companies")
    assert c.geography_keywords == ["indian"]


def test_sector_keywords_exclude_stopwords():
    c = parse_mandate("Find Indian packaged snacks companies with positive EBITDA")
    assert "find" not in c.sector_keywords
    assert "positive" not in c.sector_keywords
    assert "ebitda" not in c.sector_keywords
    assert "snacks" in c.sector_keywords


# --- screening against the real seed data -----------------------------------

def test_revenue_band_matches_prataap_and_bectors_not_bikaji(store):
    result = run_screen(store, "revenue between 1000 crore and 2000 crore")
    matched_names = {c.company.short_name for c in result.matched}
    assert matched_names == {"Prataap Snacks", "Mrs. Bectors"}
    excluded_names = {c.company.short_name for c in result.excluded}
    assert excluded_names == {"Bikaji"}


def test_bikaji_excluded_reason_names_missing_data(store):
    result = run_screen(store, "revenue between 1000 crore and 2000 crore")
    bikaji = next(c for c in result.excluded if c.company.short_name == "Bikaji")
    assert any("not loaded" in r.lower() or "no verified" in r.lower() for r in bikaji.reasons)


def test_ebitda_margin_floor_excludes_prataap(store):
    result = run_screen(store, "EBITDA margin above 12%")
    matched_names = {c.company.short_name for c in result.matched}
    assert matched_names == {"Mrs. Bectors"}
    prataap = next(c for c in result.excluded if c.company.short_name == "Prataap Snacks")
    assert "8.7%" in " ".join(prataap.reasons)


def test_sector_keyword_narrows_to_matching_brand(store):
    result = run_screen(store, "Cremica or English Oven bakery acquisition")
    matched_names = {c.company.short_name for c in result.matched}
    assert matched_names == {"Mrs. Bectors"}


def test_candidates_carry_provenance_and_sources(store):
    result = run_screen(store, "revenue above 1000 crore")
    for candidate in result.matched:
        assert candidate.observations, "a numeric filter was applied; candidate must carry the observation used"
        assert all(o.provenance.value == "VERIFIED" for o in candidate.observations)
        assert candidate.sources, "candidate must carry its source records"


def test_no_financial_filter_matches_all_on_sector_alone(store):
    result = run_screen(store, "Indian FMCG packaged foods companies")
    assert result.universe_size == 3
    assert len(result.matched) + len(result.excluded) == 3


def test_universe_notes_are_surfaced(store):
    result = run_screen(store, "snacks companies")
    assert any("not a market screen" in n for n in result.universe_notes)


# --- strategic-fit scoring (beyond keyword match) --------------------------

def test_every_candidate_gets_a_fit_score(store):
    result = run_screen(store, "revenue between 1000 crore and 2000 crore")
    for candidate in result.matched + result.excluded:
        assert candidate.fit_score is not None
        assert 0.0 <= candidate.fit_score <= 100.0
        assert candidate.fit_score_breakdown


def test_fit_score_breakdown_includes_active_mandate_dimensions(store):
    result = run_screen(store, "EBITDA margin above 12%")
    for candidate in result.matched + result.excluded:
        assert set(candidate.fit_score_breakdown.keys()) == {"sector", "geography", "margin"}
        # Mandate carried no sector keywords and only Indian companies exist -> both 1.0.
        assert candidate.fit_score_breakdown["sector"] == pytest.approx(1.0)
        assert candidate.fit_score_breakdown["geography"] == pytest.approx(1.0)


def test_fit_score_ranks_closer_misses_above_further_ones(store):
    # Prataap (8.7% margin) should score higher on the margin dimension than
    # a mandate floor it misses by less would than one it misses by more.
    tight = run_screen(store, "EBITDA margin above 9%")
    loose_miss = run_screen(store, "EBITDA margin above 20%")
    prataap_tight = next(c for c in tight.excluded if c.company.short_name == "Prataap Snacks")
    prataap_loose = next(c for c in loose_miss.excluded if c.company.short_name == "Prataap Snacks")
    assert prataap_tight.fit_score_breakdown["margin"] > prataap_loose.fit_score_breakdown["margin"]
    assert prataap_tight.fit_score > prataap_loose.fit_score


def test_matched_candidates_sorted_by_fit_score_descending(store):
    result = run_screen(store, "revenue between 1000 crore and 2000 crore")
    scores = [c.fit_score for c in result.matched]
    assert scores == sorted(scores, reverse=True)


def test_missing_observation_scores_zero_on_that_dimension(store):
    result = run_screen(store, "revenue between 1000 crore and 2000 crore")
    bikaji = next(c for c in result.excluded if c.company.short_name == "Bikaji")
    assert bikaji.fit_score_breakdown["revenue"] == pytest.approx(0.0)
