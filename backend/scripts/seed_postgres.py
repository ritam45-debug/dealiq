#!/usr/bin/env python3
"""Apply the Supabase/Postgres migrations, then load the seed-store JSON
files into the database. For local development and for the initial Supabase
seed — not for repeated production ingestion (that's the NSE/BSE adapters'
job, once their live calls are verified — see app/services/ingestion/base.py).

Usage:
    DATABASE_URL=postgresql://... python3 scripts/seed_postgres.py
"""

import os
import sys
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parent.parent.parent
MIGRATIONS_DIR = ROOT / "supabase" / "migrations"
DATA_DIR = Path(__file__).resolve().parent.parent / "app" / "data"


def apply_migrations(conn: psycopg.Connection) -> None:
    with conn.cursor() as cur:
        cur.execute("select 1 from information_schema.tables where table_name = 'companies'")
        already_applied = cur.fetchone() is not None
    for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
        if already_applied and path.name.startswith("0001_"):
            print(f"skip {path.name} (companies table already exists)")
            continue
        print(f"applying {path.name}")
        try:
            with conn.cursor() as cur:
                cur.execute(path.read_text(encoding="utf-8"))
            conn.commit()
        except psycopg.errors.DuplicateTable:
            conn.rollback()
            print(f"  (already applied — {path.name} tables exist)")


def load_seed_data(conn: psycopg.Connection) -> None:
    import json

    for path in sorted(DATA_DIR.glob("*.json")):
        raw = json.loads(path.read_text(encoding="utf-8"))
        print(f"loading {path.name}")
        with conn.cursor() as cur:
            for s in raw.get("sources", []):
                cur.execute(
                    """insert into sources (id, title, publisher, url, tier, published_on, retrieved_on, notes)
                       values (%(id)s, %(title)s, %(publisher)s, %(url)s, %(tier)s, %(published_on)s, %(retrieved_on)s, %(notes)s)
                       on conflict (id) do nothing""",
                    s,
                )
            for c in raw.get("companies", []):
                cur.execute(
                    """insert into companies (id, legal_name, short_name, company_type, country, sector,
                                               nse_symbol, bse_code, cin, brands)
                       values (%(id)s, %(legal_name)s, %(short_name)s, %(company_type)s, %(country)s, %(sector)s,
                               %(nse_symbol)s, %(bse_code)s, %(cin)s, %(brands)s)
                       on conflict (id) do nothing""",
                    {
                        "sector": None, "nse_symbol": None, "bse_code": None, "cin": None, "brands": [],
                        **c,
                    },
                )
            for d in raw.get("deals", []):
                cur.execute(
                    """insert into deals (id, name, acquirer_id, target_id, status, announced_on, summary)
                       values (%(id)s, %(name)s, %(acquirer_id)s, %(target_id)s, %(status)s, %(announced_on)s, %(summary)s)
                       on conflict (id) do nothing""",
                    d,
                )
                for e in d.get("events", []):
                    cur.execute(
                        """insert into deal_events (id, deal_id, event_date, event_type, title, detail, source_id)
                           values (%(id)s, %(deal_id)s, %(event_date)s, %(event_type)s, %(title)s, %(detail)s, %(source_id)s)
                           on conflict (id) do nothing""",
                        {**e, "deal_id": d["id"]},
                    )
                for note in raw.get("limitations", []):
                    cur.execute(
                        "insert into deal_limitations (deal_id, note) values (%s, %s)", (d["id"], note)
                    )
            for o in raw.get("observations", []):
                cur.execute(
                    """insert into financial_observations
                           (id, company_id, metric, label, value, currency, unit, period, period_end,
                            basis, provenance, source_id, source_page, published_on, verification, note)
                       values
                           (%(id)s, %(company_id)s, %(metric)s, %(label)s, %(value)s, %(currency)s, %(unit)s,
                            %(period)s, %(period_end)s, %(basis)s, %(provenance)s, %(source_id)s, %(source_page)s,
                            %(published_on)s, %(verification)s, %(note)s)
                       on conflict (id) do nothing""",
                    {
                        "source_page": None,
                        "verification": "auto_extracted",
                        "note": None,
                        "period_end": None,
                        "currency": None,
                        **o,
                    },
                )
            if raw.get("notes") and not raw.get("deals"):
                for note in raw["notes"]:
                    cur.execute(
                        "insert into dataset_notes (dataset, note) values (%s, %s)", (path.stem, note)
                    )
        conn.commit()


def main() -> None:
    dsn = os.environ.get("DATABASE_URL")
    if not dsn:
        print("Set DATABASE_URL to the target Postgres instance.", file=sys.stderr)
        sys.exit(1)
    with psycopg.connect(dsn) as conn:
        apply_migrations(conn)
        load_seed_data(conn)
    print("done")


if __name__ == "__main__":
    main()
