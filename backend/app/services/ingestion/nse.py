"""NSE corporate-announcements adapter.

Field names (symbol, sm_name, desc, attchmntFile, an_dt) are modeled on NSE's
publicly documented corporate-announcements JSON, the same shape used by
established open-source NSE clients (e.g. jugaad-data) — not captured live
in this session. See base.py's module docstring for why, and what to run
before trusting this against real data.
"""

from __future__ import annotations

from datetime import date, datetime

from app.services.ingestion.base import AnnouncementAdapter, RawAnnouncement

NSE_HOME_URL = "https://www.nseindia.com"
NSE_ANNOUNCEMENTS_URL = "https://www.nseindia.com/api/corporate-announcements"

_DATE_FORMATS = ("%d-%b-%Y %H:%M:%S", "%d-%b-%Y", "%Y-%m-%dT%H:%M:%S")


def _parse_nse_date(raw: str) -> date:
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"Unrecognised NSE date format: {raw!r}")


class NSEAnnouncementAdapter(AnnouncementAdapter):
    exchange = "NSE"

    def fetch_raw(self, symbol_or_code: str, from_date: date, to_date: date) -> list[dict]:
        import httpx

        # NSE's own site requires a prior homepage visit to set session
        # cookies before its API endpoints will respond — a documented
        # quirk of their anti-scraping setup, not something unique to
        # this adapter.
        with httpx.Client(
            timeout=15, headers={"User-Agent": "Mozilla/5.0 DEALIQ-research-adapter/0.1"}
        ) as client:
            client.get(NSE_HOME_URL)
            resp = client.get(
                NSE_ANNOUNCEMENTS_URL,
                params={
                    "index": "equities",
                    "symbol": symbol_or_code,
                    "from_date": from_date.strftime("%d-%m-%Y"),
                    "to_date": to_date.strftime("%d-%m-%Y"),
                },
            )
            resp.raise_for_status()
            return resp.json()

    def parse(self, raw_items: list[dict]) -> list[RawAnnouncement]:
        out = []
        for item in raw_items:
            date_raw = item.get("an_dt") or item.get("sort_date")
            if not date_raw:
                continue
            out.append(
                RawAnnouncement(
                    exchange="NSE",
                    symbol_or_code=item.get("symbol", ""),
                    company_name=item.get("sm_name") or item.get("companyName") or item.get("symbol", ""),
                    subject=item.get("desc") or item.get("subject") or "",
                    broadcast_date=_parse_nse_date(date_raw),
                    attachment_url=item.get("attchmntFile") or None,
                    category=item.get("smIndustry"),
                )
            )
        return out
