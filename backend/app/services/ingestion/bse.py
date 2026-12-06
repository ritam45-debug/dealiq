"""BSE corporate-announcements adapter.

Field names (SCRIP_CD, NEWSSUB, SLONGNAME, ATTACHMENTNAME,
News_submission_dt) are modeled on BSE's publicly documented
AnnSubCategoryGetData JSON, the same shape used by established open-source
BSE clients (e.g. bsedata) — not captured live in this session. See
base.py's module docstring for why, and what to run before trusting this
against real data.
"""

from __future__ import annotations

from datetime import date, datetime

from app.services.ingestion.base import AnnouncementAdapter, RawAnnouncement

BSE_ANNOUNCEMENTS_URL = "https://api.bseindia.com/BseIndiaAPI/api/AnnSubCategoryGetData/w"
BSE_ATTACHMENT_BASE = "https://www.bseindia.com/xml-data/corpfiling/AttachLive/"

_DATE_FORMATS = ("%Y-%m-%dT%H:%M:%S", "%d %b %Y %H:%M:%S", "%Y-%m-%d")


def _parse_bse_date(raw: str) -> date:
    cleaned = raw.split(".")[0]
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(cleaned, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"Unrecognised BSE date format: {raw!r}")


class BSEAnnouncementAdapter(AnnouncementAdapter):
    exchange = "BSE"

    def fetch_raw(self, symbol_or_code: str, from_date: date, to_date: date) -> list[dict]:
        import httpx

        with httpx.Client(
            timeout=15, headers={"User-Agent": "Mozilla/5.0 DEALIQ-research-adapter/0.1"}
        ) as client:
            resp = client.get(
                BSE_ANNOUNCEMENTS_URL,
                params={
                    "pageno": 1,
                    "strCat": -1,
                    "strPrevDate": from_date.strftime("%Y%m%d"),
                    "strScrip": symbol_or_code,
                    "strSearch": "P",
                    "strToDate": to_date.strftime("%Y%m%d"),
                    "strType": "C",
                    "subcategory": -1,
                },
            )
            resp.raise_for_status()
            return resp.json().get("Table", [])

    def parse(self, raw_items: list[dict]) -> list[RawAnnouncement]:
        out = []
        for item in raw_items:
            date_raw = item.get("News_submission_dt") or item.get("NEWS_DT")
            if not date_raw:
                continue
            attachment = item.get("ATTACHMENTNAME")
            out.append(
                RawAnnouncement(
                    exchange="BSE",
                    symbol_or_code=str(item.get("SCRIP_CD", "")),
                    company_name=item.get("SLONGNAME") or str(item.get("SCRIP_CD", "")),
                    subject=item.get("NEWSSUB", ""),
                    broadcast_date=_parse_bse_date(date_raw),
                    attachment_url=f"{BSE_ATTACHMENT_BASE}{attachment}" if attachment else None,
                    category=item.get("CATEGORYNAME"),
                )
            )
        return out
