"""Deal views with point-in-time discipline.

`build_deal_view(deal_id, as_of)` returns only information whose source was
published on or before `as_of`. The deal-date view uses as_of = announcement
date, so future information can never leak into the original decision.
"""

from datetime import date

from app.models.deal import DealView
from app.models.provenance import CalculatedMetric, Observation
from app.repositories.base import Store
from app.services.finance import ratios as fin_ratios
from app.services.finance.multiples import ev_to_revenue, yoy_growth


class DealNotFound(LookupError):
    pass


def _published_on(store: Store, source_id: str) -> date:
    return store.sources[source_id].published_on


def _latest(obs: list[Observation], metric: str) -> Observation | None:
    """Most recent period of a metric (by period_end, falling back to publication)."""
    matches = [o for o in obs if o.metric == metric]
    if not matches:
        return None
    return max(matches, key=lambda o: (o.period_end or o.published_on))


def _calculated(obs: list[Observation], as_of: date) -> list[CalculatedMetric]:
    """Deterministic metrics computed from stored observations.

    Everything here is grouped by company_id first: revenue, EBITDA, etc. from
    two different companies must never be paired against each other just
    because their period_end dates happen to be close or tie (e.g. two
    companies both reporting a 31 March FY-end). Grouping by company is what
    prevents that.
    """
    out: list[CalculatedMetric] = []
    ev = _latest(obs, "deal_enterprise_value_100pct")

    company_ids = {o.company_id for o in obs}
    for company_id in company_ids:
        company_obs = [o for o in obs if o.company_id == company_id]

        revenues = sorted(
            (o for o in company_obs if o.metric == "revenue_from_operations" and o.period_end),
            key=lambda o: o.period_end,
        )

        if ev and ev.company_id == company_id and revenues:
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

        # EBITDA margin: same company, same period, matched on period rather than
        # just "latest of each" so we never divide one company's FY24 EBITDA by
        # another period's revenue.
        ebitdas = [o for o in company_obs if o.metric == "ebitda"]
        for ebitda_obs in ebitdas:
            matching_revenue = next((r for r in revenues if r.period == ebitda_obs.period), None)
            if matching_revenue and ebitda_obs.currency == matching_revenue.currency and ebitda_obs.unit == matching_revenue.unit:
                out.append(
                    CalculatedMetric(
                        metric="ebitda_margin_calculated",
                        label=f"EBITDA margin ({ebitda_obs.period})",
                        value=round(fin_ratios.ebitda_margin(ebitda_obs.value, matching_revenue.value) * 100, 4),
                        unit="percent",
                        formula=f"EBITDA ÷ revenue from operations, {ebitda_obs.period}",
                        inputs=[ebitda_obs.id, matching_revenue.id],
                        as_of=as_of,
                    )
                )

        out.extend(_liquidity_leverage_efficiency(company_obs, ebitdas, as_of))

    return out


def _by_metric_period(obs: list[Observation], metric: str) -> dict[str, Observation]:
    """Latest observation for `metric`, keyed by its stated `period` string.
    If a period has more than one observation for the metric, the latest
    published_on wins — never silently averaging or picking the first."""
    out: dict[str, Observation] = {}
    for o in obs:
        if o.metric != metric:
            continue
        existing = out.get(o.period)
        if existing is None or o.published_on > existing.published_on:
            out[o.period] = o
    return out


def _liquidity_leverage_efficiency(
    company_obs: list[Observation], ebitdas: list[Observation], as_of: date
) -> list[CalculatedMetric]:
    """Liquidity, leverage and efficiency ratios computed when a company has the
    matching balance-sheet observations for the same period — every pairing is
    matched on `period` (never "latest of each"), exactly like the EBITDA
    margin above, so two different fiscal years' figures are never divided
    against each other for want of a same-period match."""
    out: list[CalculatedMetric] = []

    current_assets = _by_metric_period(company_obs, "current_assets")
    current_liabilities = _by_metric_period(company_obs, "current_liabilities")
    inventories = _by_metric_period(company_obs, "inventories")
    cash = _by_metric_period(company_obs, "cash_and_equivalents")
    total_assets = _by_metric_period(company_obs, "total_assets")
    total_debt = _by_metric_period(company_obs, "total_debt")
    equity = _by_metric_period(company_obs, "shareholders_equity")
    receivables = _by_metric_period(company_obs, "trade_receivables")
    payables = _by_metric_period(company_obs, "trade_payables")
    revenues_by_period = _by_metric_period(company_obs, "revenue_from_operations")
    ebitda_by_period = {o.period: o for o in ebitdas}

    for period, ca in current_assets.items():
        cl = current_liabilities.get(period)
        if cl is None or ca.currency != cl.currency or ca.unit != cl.unit:
            continue
        try:
            out.append(
                CalculatedMetric(
                    metric="current_ratio",
                    label=f"Current ratio ({period})",
                    value=round(fin_ratios.current_ratio(ca.value, cl.value), 4),
                    unit="x",
                    formula=f"Current assets ÷ current liabilities, {period}",
                    inputs=[ca.id, cl.id],
                    as_of=as_of,
                )
            )
        except ValueError:
            pass
        inv = inventories.get(period)
        if inv is not None and inv.currency == ca.currency and inv.unit == ca.unit:
            try:
                out.append(
                    CalculatedMetric(
                        metric="quick_ratio",
                        label=f"Quick ratio ({period})",
                        value=round(fin_ratios.quick_ratio(ca.value, inv.value, cl.value), 4),
                        unit="x",
                        formula=f"(Current assets − inventories) ÷ current liabilities, {period}",
                        inputs=[ca.id, inv.id, cl.id],
                        as_of=as_of,
                    )
                )
            except ValueError:
                pass
        c = cash.get(period)
        if c is not None and c.currency == cl.currency and c.unit == cl.unit:
            try:
                out.append(
                    CalculatedMetric(
                        metric="cash_ratio",
                        label=f"Cash ratio ({period})",
                        value=round(fin_ratios.cash_ratio(c.value, cl.value), 4),
                        unit="x",
                        formula=f"Cash and equivalents ÷ current liabilities, {period}",
                        inputs=[c.id, cl.id],
                        as_of=as_of,
                    )
                )
            except ValueError:
                pass

    for period, debt in total_debt.items():
        eq = equity.get(period)
        if eq is not None and eq.currency == debt.currency and eq.unit == debt.unit:
            try:
                out.append(
                    CalculatedMetric(
                        metric="debt_to_equity",
                        label=f"Debt-to-equity ({period})",
                        value=round(fin_ratios.debt_to_equity(debt.value, eq.value), 4),
                        unit="x",
                        formula=f"Total debt ÷ shareholders' equity, {period}",
                        inputs=[debt.id, eq.id],
                        as_of=as_of,
                    )
                )
            except ValueError:
                pass
        ta = total_assets.get(period)
        if ta is not None and ta.currency == debt.currency and ta.unit == debt.unit:
            try:
                out.append(
                    CalculatedMetric(
                        metric="debt_to_assets",
                        label=f"Debt-to-assets ({period})",
                        value=round(fin_ratios.debt_to_assets(debt.value, ta.value), 4),
                        unit="x",
                        formula=f"Total debt ÷ total assets, {period}",
                        inputs=[debt.id, ta.id],
                        as_of=as_of,
                    )
                )
            except ValueError:
                pass
        c = cash.get(period)
        ebitda_obs = ebitda_by_period.get(period)
        if c is not None and ebitda_obs is not None and c.currency == debt.currency and c.unit == debt.unit and ebitda_obs.currency == debt.currency:
            try:
                out.append(
                    CalculatedMetric(
                        metric="net_debt_to_ebitda",
                        label=f"Net debt / EBITDA ({period})",
                        value=round(fin_ratios.net_debt_to_ebitda(debt.value, c.value, ebitda_obs.value), 4),
                        unit="x",
                        formula=f"(Total debt − cash) ÷ EBITDA, {period}",
                        inputs=[debt.id, c.id, ebitda_obs.id],
                        as_of=as_of,
                    )
                )
            except ValueError:
                pass

    for period, ta in total_assets.items():
        rev = revenues_by_period.get(period)
        if rev is not None and rev.currency == ta.currency and rev.unit == ta.unit:
            try:
                out.append(
                    CalculatedMetric(
                        metric="asset_turnover",
                        label=f"Asset turnover ({period})",
                        value=round(fin_ratios.asset_turnover(rev.value, ta.value), 4),
                        unit="x",
                        formula=f"Revenue from operations ÷ total assets, {period}",
                        inputs=[rev.id, ta.id],
                        as_of=as_of,
                    )
                )
            except ValueError:
                pass

    for period, rec in receivables.items():
        rev = revenues_by_period.get(period)
        if rev is not None and rev.currency == rec.currency and rev.unit == rec.unit:
            try:
                out.append(
                    CalculatedMetric(
                        metric="receivable_days",
                        label=f"Receivable days ({period})",
                        value=round(fin_ratios.receivable_days(rec.value, rev.value), 2),
                        unit="days",
                        formula=f"Trade receivables ÷ revenue from operations × 365, {period}",
                        inputs=[rec.id, rev.id],
                        as_of=as_of,
                    )
                )
            except ValueError:
                pass

    # payable_days needs cost of goods sold, not revenue — no COGS observation
    # is loaded for TCPL yet, so it's intentionally left uncomputed here
    # rather than approximated against the wrong denominator. `payables` is
    # still collected above so trade payables show up once COGS is sourced.
    _ = payables

    return out


def build_deal_view(store: Store, deal_id: str, as_of: date | None = None) -> DealView:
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
