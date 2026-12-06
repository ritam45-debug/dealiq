"""Ingestion adapter contracts: fetch real corporate disclosures from stock-
exchange sources and turn them into `RawAnnouncement` records with enough
provenance to build a `Source` — an exchange-filed company announcement is a
tier-2 company disclosure, not a tier-1 regulatory filing (that's reserved
for the regulator's own order, e.g. a SEBI notice).

IMPORTANT — network access in this development environment:
This sandbox's egress proxy does not allow outbound calls to nseindia.com,
bseindia.com or sec.gov: direct connection attempts to all three were
rejected at the proxy (connect_rejected / HTTP 403) when checked while
building this module. Fetching their JSON API endpoints was also declined by
this coding session's own safety classifier as unauthorised access,
independent of that network restriction. So `fetch_raw()` below is written
and documented against each exchange's publicly documented JSON shape (the
same field names used by established open-source clients such as
jugaad-data / bsedata), not against a response captured live in this session.
It has not been proven against a live call.

Before relying on these adapters:
  - set DEALIQ_ALLOW_LIVE_INGESTION=1 and run `pytest -m live_ingestion`
    from an environment with normal internet access (the Render deployment,
    or a developer's own machine) — see tests/test_ingestion_adapters.py
  - treat the parsing logic as reviewed-but-unverified-live until that run
    has actually gone green against each exchange
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date

from pydantic import BaseModel

from app.models.provenance import Source, SourceTier


class RawAnnouncement(BaseModel):
    """One exchange corporate-announcement record, before it becomes a Source."""

    exchange: str  # "NSE" | "BSE"
    symbol_or_code: str
    company_name: str
    subject: str
    broadcast_date: date
    attachment_url: str | None = None
    category: str | None = None


class AnnouncementAdapter(ABC):
    """One implementation per exchange. `fetch_raw` is the real HTTP call;
    `parse` is pure and is what the unit tests in this phase actually
    exercise (no network, no live assertions about real filings)."""

    exchange: str

    @abstractmethod
    def fetch_raw(self, symbol_or_code: str, from_date: date, to_date: date) -> list[dict]:
        """Real HTTP call. Requires outbound internet to the exchange — see
        module docstring for why that isn't available in this dev sandbox."""

    @abstractmethod
    def parse(self, raw_items: list[dict]) -> list[RawAnnouncement]:
        """Pure parsing, no I/O. This is what's unit-tested here."""

    def fetch(self, symbol_or_code: str, from_date: date, to_date: date) -> list[RawAnnouncement]:
        return self.parse(self.fetch_raw(symbol_or_code, from_date, to_date))

    @staticmethod
    def to_source(item: RawAnnouncement, *, source_id: str, retrieved_on: date) -> Source:
        if item.attachment_url is None:
            raise ValueError(f"Cannot build a Source for {item.subject!r} without an attachment URL")
        return Source(
            id=source_id,
            title=item.subject,
            publisher=f"{item.company_name} via {item.exchange}",
            url=item.attachment_url,
            tier=SourceTier.COMPANY_DISCLOSURE,
            published_on=item.broadcast_date,
            retrieved_on=retrieved_on,
        )
