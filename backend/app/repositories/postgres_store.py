"""Postgres-backed store — Phase 2.

Reads the whole dataset into memory once per construction, validated through
the same Pydantic models the seed store uses, so a malformed or unsourced row
fails fast exactly like a malformed seed file does. This is deliberately not
query-scoped: at the data volumes this phase deals with (tens of companies,
hundreds of observations) reading everything once is simpler and just as
fast as per-request querying. A later phase should move to scoped repository
methods once the dataset outgrows comfortable in-memory size — see
docs/ARCHITECTURE.md.

Schema: supabase/migrations/0001_initial_schema.sql + 0002_dataset_notes_and_limitations.sql.
"""

from __future__ import annotations

from collections import defaultdict

import psycopg
from psycopg.rows import dict_row

from app.models.deal import Company, Deal, DealEvent
from app.models.provenance import Observation, Source


class PostgresStore:
    def __init__(self, dsn: str):
        self.sources: dict[str, Source] = {}
        self.companies: dict[str, Company] = {}
        self.deals: dict[str, Deal] = {}
        self.observations: list[Observation] = []
        self.limitations: dict[str, list[str]] = {}
        self.notes: dict[str, list[str]] = {}
        self._load(dsn)
        self._check_integrity()

    def _load(self, dsn: str) -> None:
        with psycopg.connect(dsn, row_factory=dict_row) as conn:
            with conn.cursor() as cur:
                cur.execute("select * from sources")
                for row in cur.fetchall():
                    self.sources[row["id"]] = Source.model_validate(row)

                cur.execute("select * from companies")
                for row in cur.fetchall():
                    self.companies[row["id"]] = Company.model_validate(row)

                cur.execute("select * from financial_observations")
                for row in cur.fetchall():
                    self.observations.append(Observation.model_validate(row))

                cur.execute("select * from deal_events order by deal_id, event_date")
                events_by_deal: dict[str, list[DealEvent]] = defaultdict(list)
                for row in cur.fetchall():
                    events_by_deal[row["deal_id"]].append(DealEvent.model_validate(row))

                cur.execute("select * from deals")
                for row in cur.fetchall():
                    deal_id = row["id"]
                    self.deals[deal_id] = Deal.model_validate({**row, "events": events_by_deal.get(deal_id, [])})

                cur.execute("select deal_id, note from deal_limitations order by id")
                for row in cur.fetchall():
                    self.limitations.setdefault(row["deal_id"], []).append(row["note"])

                cur.execute("select dataset, note from dataset_notes order by id")
                for row in cur.fetchall():
                    self.notes.setdefault(row["dataset"], []).append(row["note"])

    def _check_integrity(self) -> None:
        # Same checks as SeedStore — a Postgres row that violates these would
        # already be rejected by the schema's own triggers/checks on insert,
        # but this guards against data loaded outside the app (e.g. a manual
        # psql insert) too.
        for o in self.observations:
            if o.source_id not in self.sources:
                raise ValueError(f"Observation {o.id} cites unknown source {o.source_id}")
            if o.company_id not in self.companies:
                raise ValueError(f"Observation {o.id} references unknown company {o.company_id}")
            src = self.sources[o.source_id]
            if o.provenance.value == "VERIFIED" and src.tier > 2:
                raise ValueError(f"Observation {o.id} is VERIFIED but its source is tier {src.tier}")
        for d in self.deals.values():
            for party in (d.acquirer_id, d.target_id):
                if party not in self.companies:
                    raise ValueError(f"Deal {d.id} references unknown company {party}")
