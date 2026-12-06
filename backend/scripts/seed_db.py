"""Load the version-controlled seed data (app/data/*.json) into Postgres/Supabase.

Usage (from backend/):
    DATABASE_URL=postgresql://... python -m scripts.seed_db

Idempotent: re-running upserts the same rows.
"""

import sys

import psycopg

from app.core.config import get_settings
from app.repositories.seed_store import SeedStore


def main() -> int:
    settings = get_settings()
    if not settings.database_configured:
        print("DATABASE_URL is not set. Nothing to seed.", file=sys.stderr)
        return 1
    store = SeedStore()
    with psycopg.connect(settings.database_url.get_secret_value()) as conn, conn.cursor() as cur:
        for s in store.sources.values():
            cur.execute(
                """insert into sources (id, title, publisher, url, tier, published_on, retrieved_on, notes)
                   values (%s,%s,%s,%s,%s,%s,%s,%s)
                   on conflict (id) do update set title=excluded.title, url=excluded.url, tier=excluded.tier,
                     published_on=excluded.published_on, retrieved_on=excluded.retrieved_on, notes=excluded.notes""",
                (s.id, s.title, s.publisher, str(s.url), int(s.tier), s.published_on, s.retrieved_on, s.notes),
            )
        for c in store.companies.values():
            cur.execute(
                """insert into companies (id, legal_name, short_name, company_type, country, sector,
                                          nse_symbol, bse_code, cin, brands)
                   values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                   on conflict (id) do update set legal_name=excluded.legal_name, brands=excluded.brands,
                     updated_at=now()""",
                (c.id, c.legal_name, c.short_name, c.company_type.value, c.country, c.sector,
                 c.nse_symbol, c.bse_code, c.cin, c.brands),
            )
        for d in store.deals.values():
            cur.execute(
                """insert into deals (id, name, acquirer_id, target_id, status, announced_on, summary)
                   values (%s,%s,%s,%s,%s,%s,%s)
                   on conflict (id) do update set status=excluded.status, summary=excluded.summary""",
                (d.id, d.name, d.acquirer_id, d.target_id, d.status, d.announced_on, d.summary),
            )
            for e in d.events:
                cur.execute(
                    """insert into deal_events (id, deal_id, event_date, event_type, title, detail, source_id)
                       values (%s,%s,%s,%s,%s,%s,%s)
                       on conflict (id) do update set detail=excluded.detail""",
                    (e.id, d.id, e.event_date, e.event_type, e.title, e.detail, e.source_id),
                )
        for o in store.observations:
            cur.execute(
                """insert into financial_observations (id, company_id, metric, label, value, currency, unit,
                     period, period_end, basis, provenance, source_id, source_page, published_on,
                     verification, note)
                   values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                   on conflict (id) do update set value=excluded.value, verification=excluded.verification,
                     note=excluded.note""",
                (o.id, o.company_id, o.metric, o.label, o.value, o.currency, o.unit, o.period, o.period_end,
                 o.basis.value, o.provenance.value, o.source_id, o.source_page, o.published_on,
                 o.verification.value, o.note),
            )
        # Phase 2: narrative notes (migration 0002). Re-inserted idempotently by
        # clearing and re-writing per deal/dataset, since these are plain text
        # rows with no natural unique key to upsert on.
        for deal_id, deal_notes in store.limitations.items():
            cur.execute("delete from deal_limitations where deal_id = %s", (deal_id,))
            for note in deal_notes:
                cur.execute("insert into deal_limitations (deal_id, note) values (%s, %s)", (deal_id, note))
        for dataset, dataset_notes in store.notes.items():
            cur.execute("delete from dataset_notes where dataset = %s", (dataset,))
            for note in dataset_notes:
                cur.execute("insert into dataset_notes (dataset, note) values (%s, %s)", (dataset, note))
        conn.commit()
    print(f"Seeded {len(store.sources)} sources, {len(store.companies)} companies, "
          f"{len(store.deals)} deals, {len(store.observations)} observations, "
          f"{sum(len(v) for v in store.limitations.values())} deal-limitation notes, "
          f"{sum(len(v) for v in store.notes.values())} dataset notes.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
