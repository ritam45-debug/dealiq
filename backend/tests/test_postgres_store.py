"""PostgresStore parity with SeedStore.

Skipped automatically if DATABASE_URL isn't set or the database isn't
reachable — these are integration tests against a real local Postgres, not
unit tests. Apply supabase/migrations/*.sql and run
`python -m scripts.seed_db` against DATABASE_URL first (see README's
"Database" section) so the tables have data to load.
"""

import os

import psycopg
import pytest

from app.repositories.postgres_store import PostgresStore
from app.repositories.seed_store import SeedStore
from app.services.deals import build_deal_view
from app.services.screening import run_screen

DSN = os.environ.get("DATABASE_URL")


def _db_reachable() -> bool:
    if not DSN:
        return False
    try:
        with psycopg.connect(DSN, connect_timeout=2):
            return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not _db_reachable(), reason="DATABASE_URL not set or Postgres unreachable")


@pytest.fixture(scope="module")
def pg_store():
    return PostgresStore(DSN)


def test_loads_same_companies_as_seed_store(pg_store):
    seed = SeedStore()
    assert set(pg_store.companies) == set(seed.companies)


def test_loads_same_observation_count_as_seed_store(pg_store):
    seed = SeedStore()
    assert len(pg_store.observations) == len(seed.observations)


def test_deal_view_matches_seed_store(pg_store):
    seed = SeedStore()
    pg_view = build_deal_view(pg_store, "tcpl-capital-foods-2024")
    seed_view = build_deal_view(seed, "tcpl-capital-foods-2024")
    assert len(pg_view.observations) == len(seed_view.observations)
    assert len(pg_view.calculated) == len(seed_view.calculated)
    assert pg_view.limitations == seed_view.limitations


def test_screening_matches_seed_store(pg_store):
    seed = SeedStore()
    pg_result = run_screen(pg_store, "revenue between 1000 crore and 2000 crore")
    seed_result = run_screen(seed, "revenue between 1000 crore and 2000 crore")
    assert {c.company.id for c in pg_result.matched} == {c.company.id for c in seed_result.matched}


def test_dataset_notes_loaded(pg_store):
    assert pg_store.notes.get("screening_universe_fmcg_snacks")
