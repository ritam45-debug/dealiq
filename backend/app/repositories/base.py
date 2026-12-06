"""The read-only store shape both repositories satisfy.

SeedStore (version-controlled JSON, always available) and PostgresStore
(Phase 2, used once DATABASE_URL is set) are structurally interchangeable:
services call `get_store()` and never import a concrete class, so switching
backends is a config change, not a code change.
"""

from __future__ import annotations

from typing import Protocol

from app.models.deal import Company, Deal
from app.models.provenance import Observation, Source


class Store(Protocol):
    sources: dict[str, Source]
    companies: dict[str, Company]
    deals: dict[str, Deal]
    observations: list[Observation]
    limitations: dict[str, list[str]]
    notes: dict[str, list[str]]
