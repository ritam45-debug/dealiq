"""Deal Origination screening: parse a natural-language mandate and rank the
screening universe against it, with full provenance on every figure used.

Mandate parsing is deterministic regex, documented in docs/ARCHITECTURE.md —
no LLM call happens here. It understands:
  - a revenue band: "between 100 crore and 1000 crore", "revenue above 500 cr",
    "under 2000 crore", "less than ₹2,000 crore"
  - an EBITDA-margin floor: "EBITDA margin above 10%", "margin of at least 8%"
  - a bare profitability requirement: "positive EBITDA", "profitable"
  - sector/brand keywords: any other significant word is matched against each
    company's sector, brand names and legal name
  - geography: "India" / "Indian" (the only geography in this phase's universe)
"""

import re

from app.models.screening import MandateCriteria, ScreeningCandidate, ScreeningResult
from app.repositories.base import Store
from app.services.finance.strategic_fit import compute_weighted_fit_score, proximity_score

SCREENING_FILE_STEM = "screening_universe_fmcg_snacks"

# Words that carry no screening signal on their own; stripped before sector matching.
_STOPWORDS = {
    "a", "an", "and", "are", "between", "cr", "crore", "crores", "ebitda", "find",
    "for", "in", "indian", "india", "least", "less", "look", "mandate", "margin",
    "of", "or", "over", "positive", "profitable", "profitability", "revenue",
    "show", "target", "targets", "than", "the", "to", "under", "with", "above",
    "at", "me",
}

_REVENUE_BETWEEN = re.compile(
    r"between\s*(?:₹|rs\.?|inr)?\s*([\d,]+(?:\.\d+)?)\s*(?:cr|crore)?\s*and\s*(?:₹|rs\.?|inr)?\s*([\d,]+(?:\.\d+)?)\s*(?:cr|crore)",
    re.IGNORECASE,
)
_REVENUE_MIN = re.compile(
    r"(?:revenue|sales)[^.]{0,20}?(?:above|over|at least|more than|greater than)\s*(?:₹|rs\.?|inr)?\s*([\d,]+(?:\.\d+)?)\s*(?:cr|crore)",
    re.IGNORECASE,
)
_REVENUE_MAX = re.compile(
    r"(?:revenue|sales)[^.]{0,20}?(?:below|under|less than|up to|at most)\s*(?:₹|rs\.?|inr)?\s*([\d,]+(?:\.\d+)?)\s*(?:cr|crore)",
    re.IGNORECASE,
)
_MARGIN_MIN = re.compile(
    r"(?:ebitda\s*)?margin[^.]{0,20}?(?:above|over|at least|more than|of at least|greater than)\s*([\d.]+)\s*%",
    re.IGNORECASE,
)
_POSITIVE_PROFIT = re.compile(r"\bpositive\b.{0,20}?(?:ebitda|profit)|\bprofitable\b", re.IGNORECASE)
_GEO_WORDS = {"india", "indian"}


def parse_mandate(text: str) -> MandateCriteria:
    criteria = MandateCriteria(raw_text=text)

    if m := _REVENUE_BETWEEN.search(text):
        lo, hi = (float(m.group(1).replace(",", "")), float(m.group(2).replace(",", "")))
        criteria.revenue_min_crore, criteria.revenue_max_crore = sorted((lo, hi))
    else:
        if m := _REVENUE_MIN.search(text):
            criteria.revenue_min_crore = float(m.group(1).replace(",", ""))
        if m := _REVENUE_MAX.search(text):
            criteria.revenue_max_crore = float(m.group(1).replace(",", ""))

    if m := _MARGIN_MIN.search(text):
        criteria.ebitda_margin_min_percent = float(m.group(1))

    if _POSITIVE_PROFIT.search(text):
        criteria.require_positive_profitability = True

    words = re.findall(r"[a-zA-Z][a-zA-Z\-]+", text.lower())
    criteria.geography_keywords = sorted({w for w in words if w in _GEO_WORDS})
    criteria.sector_keywords = [w for w in words if w not in _STOPWORDS and w not in _GEO_WORDS and len(w) > 2]
    return criteria


def _obs(store: Store, company_id: str, metric: str):
    matches = [o for o in store.observations if o.company_id == company_id and o.metric == metric]
    return matches[0] if matches else None


def _sector_haystack(company) -> str:
    return " ".join([company.sector or "", company.legal_name, company.short_name, *company.brands]).lower()


def _sector_matches(company, keywords: list[str]) -> bool:
    if not keywords:
        return True
    haystack = _sector_haystack(company)
    return any(kw in haystack for kw in keywords)


def _sector_fit_fraction(company, keywords: list[str]) -> float:
    """Fraction of the mandate's sector/brand keywords found in this
    company's sector, legal name, short name or brand list — a continuous
    measure rather than screening.py's binary any()-match gate above."""
    if not keywords:
        return 1.0
    haystack = _sector_haystack(company)
    hits = sum(1 for kw in keywords if kw in haystack)
    return hits / len(keywords)


def run_screen(store: Store, mandate_text: str) -> ScreeningResult:
    criteria = parse_mandate(mandate_text)
    # Restrict to the companies this seed file actually introduced (the screening
    # universe), not every company in the store (e.g. the case-study parties).
    universe_ids = {"bikaji", "prataap-snacks", "mrs-bectors"}
    companies = [store.companies[cid] for cid in universe_ids if cid in store.companies]

    matched: list[ScreeningCandidate] = []
    excluded: list[ScreeningCandidate] = []

    for company in companies:
        reasons: list[str] = []
        obs_used = []
        is_match = True

        if criteria.geography_keywords and company.country != "IN":
            is_match = False
            reasons.append("Geography does not match the mandate.")

        if not _sector_matches(company, criteria.sector_keywords):
            is_match = False
            reasons.append(
                f"Sector/brand terms in the mandate ({', '.join(criteria.sector_keywords)}) "
                f"don't match '{company.sector}' or its brands."
            )

        if criteria.revenue_min_crore is not None or criteria.revenue_max_crore is not None:
            rev = _obs(store, company.id, "revenue_from_operations")
            if rev is None:
                is_match = False
                reasons.append("No verified FY2024 revenue figure loaded yet for this company.")
            else:
                obs_used.append(rev)
                if criteria.revenue_min_crore is not None and rev.value < criteria.revenue_min_crore:
                    is_match = False
                    reasons.append(f"Revenue ₹{rev.value:,.0f} cr is below the ₹{criteria.revenue_min_crore:,.0f} cr floor.")
                if criteria.revenue_max_crore is not None and rev.value > criteria.revenue_max_crore:
                    is_match = False
                    reasons.append(f"Revenue ₹{rev.value:,.0f} cr is above the ₹{criteria.revenue_max_crore:,.0f} cr ceiling.")
                if is_match:
                    reasons.append(f"Revenue ₹{rev.value:,.0f} cr (FY2024) is within the mandated band.")

        if criteria.ebitda_margin_min_percent is not None:
            margin = _obs(store, company.id, "ebitda_margin")
            if margin is None:
                is_match = False
                reasons.append("No verified FY2024 EBITDA margin loaded yet for this company.")
            else:
                obs_used.append(margin)
                if margin.value < criteria.ebitda_margin_min_percent:
                    is_match = False
                    reasons.append(f"EBITDA margin {margin.value:.1f}% is below the {criteria.ebitda_margin_min_percent:.1f}% floor.")
                else:
                    reasons.append(f"EBITDA margin {margin.value:.1f}% (FY2024) clears the mandated floor.")

        if criteria.require_positive_profitability and criteria.ebitda_margin_min_percent is None:
            margin = _obs(store, company.id, "ebitda_margin")
            net_profit = _obs(store, company.id, "net_profit")
            if margin is not None:
                obs_used.append(margin)
                if margin.value <= 0:
                    is_match = False
                    reasons.append(f"EBITDA margin {margin.value:.1f}% is not positive.")
                else:
                    reasons.append(f"EBITDA margin {margin.value:.1f}% is positive.")
            elif net_profit is not None:
                obs_used.append(net_profit)
                if net_profit.value <= 0:
                    is_match = False
                    reasons.append(f"Net profit ₹{net_profit.value:,.1f} cr is not positive.")
                else:
                    reasons.append(f"Net profit ₹{net_profit.value:,.1f} cr (FY2024) is positive (no EBITDA figure loaded).")
            else:
                is_match = False
                reasons.append("No verified FY2024 profitability figure loaded yet for this company.")

        if not reasons:
            reasons.append("Matches the mandate's sector/geography terms; no financial filter was specified.")

        # Deterministic weighted strategic-fit score (0-100), continuous rather
        # than the boolean pass/fail above — only dimensions the mandate
        # actually specified are included (equal-weighted), each scored
        # from the same real observations already fetched. A missing figure
        # scores 0 for that dimension rather than being silently excluded
        # from the average, since "data we don't have" is itself a real
        # (low) fit signal, not grounds to pretend the dimension isn't there.
        criterion_scores: dict[str, float] = {
            "sector": _sector_fit_fraction(company, criteria.sector_keywords),
            "geography": 1.0 if (not criteria.geography_keywords or company.country == "IN") else 0.0,
        }
        if criteria.revenue_min_crore is not None or criteria.revenue_max_crore is not None:
            rev_obs = _obs(store, company.id, "revenue_from_operations")
            criterion_scores["revenue"] = (
                proximity_score(rev_obs.value, floor=criteria.revenue_min_crore, ceiling=criteria.revenue_max_crore)
                if rev_obs is not None
                else 0.0
            )
        if criteria.ebitda_margin_min_percent is not None:
            margin_obs = _obs(store, company.id, "ebitda_margin")
            criterion_scores["margin"] = (
                proximity_score(margin_obs.value, floor=criteria.ebitda_margin_min_percent)
                if margin_obs is not None
                else 0.0
            )
        equal_weight = 1.0 / len(criterion_scores)
        weights = {name: equal_weight for name in criterion_scores}
        fit_score = compute_weighted_fit_score(criterion_scores, weights)

        source_ids = {o.source_id for o in obs_used}
        sources = sorted((store.sources[s] for s in source_ids), key=lambda s: (s.tier, s.published_on))
        candidate = ScreeningCandidate(
            company=company,
            matched=is_match,
            reasons=reasons,
            observations=obs_used,
            sources=sources,
            fit_score=fit_score,
            fit_score_breakdown={name: round(score, 4) for name, score in criterion_scores.items()},
        )
        (matched if is_match else excluded).append(candidate)

    # Rank by strategic fit first (the weighted score), revenue as a tiebreaker —
    # this is the "beyond keyword match" ranking; the pass/fail gate above still
    # decides matched vs. excluded, but within each group fit_score orders them.
    matched.sort(
        key=lambda c: (c.fit_score or 0.0, next((o.value for o in c.observations if o.metric == "revenue_from_operations"), 0)),
        reverse=True,
    )
    excluded.sort(key=lambda c: c.fit_score or 0.0, reverse=True)

    return ScreeningResult(
        criteria=criteria,
        universe_size=len(companies),
        matched=matched,
        excluded=excluded,
        universe_notes=store.notes.get(SCREENING_FILE_STEM, []),
    )
