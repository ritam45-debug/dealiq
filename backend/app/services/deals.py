"""Deal views with point-in-time discipline.

`build_deal_view(deal_id, as_of)` returns only information whose source was
published on or before `as_of`. The deal-date view uses as_of = announcement
date, so future information can never leak into the original decision.
"""

from datetime import date

from app.models.deal import DealView
from app.models.provenance import CalculatedMetric, Observation
from app.repositories.seed_store import SeedStore
from app.services.finance.multiples import ev_to_revenue, yoy_growth


class DealNotFound(LookupError):
    pass


def _published_on(store: SeedStore, source_id: str) -> date:
    return store.sources[source_id].published_on


def _latest(obs: list[Observation], metric: str) -> Observation | None:
    """Most recent period of a metric (by period_end, falling back to publication)."""
    matches = [o for o in obs if o.metric == metric]
    if not matches:
        return None
    return max(matches, key=lambda o: (o.period_end or o.published_on))


def _calculated(obs: list[Observation], as_of: date) -> list[CalculatedMetric]:
    out: list[CalculatedMetric] = []
    ev = _latest(obs, "deal_enterprise_value_100pct")
    revenues = sorted(
        (o for o in obs if o.metric == "revenue_from_operations" and o.period_end),
        key=lambda o: o.period_end,
    )
    if ev and revenues:
        latest = revenues[-1]
        if ev.currency == latest.currency and ev.unit == latest.unit:
            out.append(
                CalculatedMetric(
                    metric="ev_to_revenue_trailing",
                    label=f"EV / Revenue ({latest.period})",
                    value=round(ev_to_revenue(ev.value, latest.value), 4),
                    unit="x",
                    formula="Enterprise value (100%) ÷ revenue from operations, latest reported full year",
                    inputs=[ev.id, latest.id],
                    as_of=as_of,
                )
            )
    for prev, cur in zip(revenues, revenues[1:]):
        out.append(
            CalculatedMetric(
                metric="revenue_yoy_growth",
                label=f"Revenue growth {cur.period}",
                value=round(yoy_growth(cur.value, prev.value) * 100, 4),
                unit="percent",
                formula=f"{cur.period} revenue ÷ {prev.period} revenue − 1",
                inputs=[prev.id, cur.id],
                as_of=as_of,
            )
        )
    return out


def build_deal_view(store: SeedStore, deal_id: str, as_of: date | None = None) -> DealView:
    deal = store.deals.get(deal_id)
    if deal is None:
        raise DealNotFound(deal_id)
    is_deal_date = as_of is None
    as_of = as_of or deal.announced_on

    party_ids = {deal.acquirer_id, deal.target_id}
    all_obs = [o for o in store.observations if o.company_id in party_ids]
    visible = [o for o in all_obs if o.published_on <= as_of and _published_on(store, o.source_id) <= as_of]
    events = [
        e for e in deal.events if e.event_date <= as_of and _published_on(store, e.source_id) <= as_of
    ]
    hidden_events = len(deal.events) - len(events)

    source_ids = {o.source_id for o in visible} | {e.source_id for e in events}
    # Also surface announcement-day disclosures that are registered but not yet extracted
    # (e.g. the investor presentation), so analysts can see what is still to ingest.
    source_ids |= {
        s.id for s in store.sources.values() if s.published_on == deal.announced_on <= as_of
    }
    sources = sorted((store.sources[s] for s in source_ids), key=lambda s: (s.tier, s.published_on))

    return DealView(
        # The deal record carries its own event list; strip it to the visible events so
        # nothing after as_of leaks through the nested object.
        deal=deal.model_copy(update={"events": sorted(events, key=lambda e: e.event_date)}),
        as_of=as_of,
        is_deal_date_view=is_deal_date or as_of == deal.announced_on,
        acquirer=store.companies[deal.acquirer_id],
        target=store.companies[deal.target_id],
        events=sorted(events, key=lambda e: e.event_date),
        observations=visible,
        calculated=_calculated(visible, as_of),
        sources=sources,
        excluded_after_as_of=(len(all_obs) - len(visible)) + hidden_events,
        limitations=store.limitations.get(deal_id, []),
    )
