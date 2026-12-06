"""Read-only store backed by version-controlled seed files in app/data/.

Used when no database is configured, and as the canonical source for the
Supabase seed in Phase 2. Validates every record through the Pydantic models
on load, so a malformed or unsourced entry fails fast.
"""

import json
from functools import lru_cache
from pathlib import Path

from app.models.deal import Company, Deal
from app.models.provenance import Observation, Source

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


class SeedStore:
    def __init__(self, data_dir: Path = DATA_DIR):
        self.sources: dict[str, Source] = {}
        self.companies: dict[str, Company] = {}
        self.deals: dict[str, Deal] = {}
        self.observations: list[Observation] = []
        self.limitations: dict[str, list[str]] = {}
        # Notes that apply to a whole seed file rather than one deal (e.g. the
        # screening-universe's scope disclaimers), keyed by the file's stem so
        # a service can find the notes for the dataset it cares about.
        self.notes: dict[str, list[str]] = {}
        for path in sorted(data_dir.glob("*.json")):
            self._load(path.stem, json.loads(path.read_text(encoding="utf-8")))
        self._check_integrity()

    def _load(self, file_stem: str, raw: dict) -> None:
        for s in raw.get("sources", []):
            self.sources[s["id"]] = Source.model_validate(s)
        for c in raw.get("companies", []):
            self.companies[c["id"]] = Company.model_validate(c)
        deal_ids = []
        for d in raw.get("deals", []):
            deal = Deal.model_validate(d)
            self.deals[deal.id] = deal
            deal_ids.append(deal.id)
        self.observations += [Observation.model_validate(o) for o in raw.get("observations", [])]
        for deal_id in deal_ids:
            self.limitations[deal_id] = list(raw.get("limitations", []))
        if raw.get("notes"):
            self.notes[file_stem] = list(raw["notes"])

    def _check_integrity(self) -> None:
        for o in self.observations:
            if o.source_id not in self.sources:
                raise ValueError(f"Observation {o.id} cites unknown source {o.source_id}")
            if o.company_id not in self.companies:
                raise ValueError(f"Observation {o.id} references unknown company {o.company_id}")
            src = self.sources[o.source_id]
            if o.provenance.value == "VERIFIED" and src.tier > 2:
                raise ValueError(f"Observation {o.id} is VERIFIED but its source is tier {src.tier}")
            if o.published_on < src.published_on:
                raise ValueError(f"Observation {o.id} predates its source publication")
        for d in self.deals.values():
            for party in (d.acquirer_id, d.target_id):
                if party not in self.companies:
                    raise ValueError(f"Deal {d.id} references unknown company {party}")
            for e in d.events:
                if e.source_id not in self.sources:
                    raise ValueError(f"Deal event {e.id} cites unknown source {e.source_id}")


@lru_cache
def _seed_store() -> SeedStore:
    return SeedStore()


@lru_cache
def get_store():
    """The store services should use. Returns a PostgresStore when
    DATABASE_URL is configured (Phase 2+), otherwise the version-controlled
    seed store — same shape either way, see app/repositories/base.py."""
    from app.core.config import get_settings

    settings = get_settings()
    if settings.database_configured:
        from app.repositories.postgres_store import PostgresStore

        return PostgresStore(settings.database_url.get_secret_value())
    return _seed_store()
