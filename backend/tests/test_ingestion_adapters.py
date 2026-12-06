"""NSE/BSE ingestion adapter tests.

The fixture dicts below are SYNTHETIC — hand-built to match each exchange's
documented JSON field names (see nse.py / bse.py docstrings). They are not
real filings and must never be treated as real company data; they exist
only to exercise the pure `parse()` methods, which take no network.

Live-call tests are marked `live_ingestion` and skipped by default: this
sandbox's egress proxy blocks nseindia.com/bseindia.com directly (confirmed
while building this module), so `fetch_raw()` cannot be proven here. Run
with DEALIQ_ALLOW_LIVE_INGESTION=1 from an environment with normal internet
access before trusting these adapters against real data.
"""

import os
from datetime import date

import pytest

from app.models.provenance import SourceTier
from app.services.ingestion.base import RawAnnouncement
from app.services.ingestion.bse import BSEAnnouncementAdapter
from app.services.ingestion.nse import NSEAnnouncementAdapter

# --- NSE --------------------------------------------------------------------

_NSE_SYNTHETIC_FIXTURE = [
    {
        "symbol": "EXAMPLE",
        "sm_name": "Example Snacks Limited",
        "desc": "Outcome of Board Meeting - Audited Financial Results",
        "an_dt": "20-May-2024 18:32:00",
        "attchmntFile": "https://nsearchives.nseindia.com/corporate/EXAMPLE_20052024183200_1.pdf",
        "smIndustry": "FMCG",
    },
    {
        "symbol": "EXAMPLE",
        "sm_name": "Example Snacks Limited",
        "desc": "Investor Presentation",
        "an_dt": "20-May-2024",  # date-only variant, no time component
        "attchmntFile": None,
    },
]


def test_nse_adapter_parses_documented_fields():
    adapter = NSEAnnouncementAdapter()
    parsed = adapter.parse(_NSE_SYNTHETIC_FIXTURE)
    assert len(parsed) == 2
    first = parsed[0]
    assert isinstance(first, RawAnnouncement)
    assert first.exchange == "NSE"
    assert first.company_name == "Example Snacks Limited"
    assert first.broadcast_date == date(2024, 5, 20)
    assert first.attachment_url is not None


def test_nse_adapter_handles_date_only_format():
    adapter = NSEAnnouncementAdapter()
    parsed = adapter.parse([_NSE_SYNTHETIC_FIXTURE[1]])
    assert parsed[0].broadcast_date == date(2024, 5, 20)
    assert parsed[0].attachment_url is None


def test_nse_adapter_skips_items_with_no_date():
    adapter = NSEAnnouncementAdapter()
    parsed = adapter.parse([{"symbol": "X", "desc": "no date field"}])
    assert parsed == []


def test_nse_to_source_requires_attachment():
    adapter = NSEAnnouncementAdapter()
    no_attachment = adapter.parse([_NSE_SYNTHETIC_FIXTURE[1]])[0]
    with pytest.raises(ValueError, match="attachment"):
        adapter.to_source(no_attachment, source_id="src-x", retrieved_on=date(2026, 12, 6))


def test_nse_to_source_builds_tier2_source():
    adapter = NSEAnnouncementAdapter()
    item = adapter.parse(_NSE_SYNTHETIC_FIXTURE)[0]
    src = adapter.to_source(item, source_id="src-example-fy24", retrieved_on=date(2026, 12, 6))
    assert src.tier == SourceTier.COMPANY_DISCLOSURE
    assert "via NSE" in src.publisher


# --- BSE --------------------------------------------------------------------

_BSE_SYNTHETIC_FIXTURE = [
    {
        "SCRIP_CD": "500001",
        "SLONGNAME": "Example Bakery Specialities Ltd",
        "NEWSSUB": "Board Meeting Outcome - FY24 Results",
        "News_submission_dt": "2024-05-31T16:45:12.000",
        "ATTACHMENTNAME": "abcd1234-ex-fy24.pdf",
        "CATEGORYNAME": "Result",
    },
    {
        "SCRIP_CD": "500001",
        "NEWSSUB": "Newspaper Publication",
        "News_submission_dt": "2024-06-01",
        "ATTACHMENTNAME": None,
    },
]


def test_bse_adapter_parses_documented_fields():
    adapter = BSEAnnouncementAdapter()
    parsed = adapter.parse(_BSE_SYNTHETIC_FIXTURE)
    assert len(parsed) == 2
    first = parsed[0]
    assert first.exchange == "BSE"
    assert first.company_name == "Example Bakery Specialities Ltd"
    assert first.broadcast_date == date(2024, 5, 31)
    assert first.attachment_url == "https://www.bseindia.com/xml-data/corpfiling/AttachLive/abcd1234-ex-fy24.pdf"


def test_bse_adapter_falls_back_to_scrip_code_when_name_missing():
    adapter = BSEAnnouncementAdapter()
    parsed = adapter.parse([_BSE_SYNTHETIC_FIXTURE[1]])
    assert parsed[0].company_name == "500001"
    assert parsed[0].attachment_url is None


def test_bse_to_source_builds_tier2_source():
    adapter = BSEAnnouncementAdapter()
    item = adapter.parse(_BSE_SYNTHETIC_FIXTURE)[0]
    src = adapter.to_source(item, source_id="src-example-fy24-bse", retrieved_on=date(2026, 12, 6))
    assert src.tier == SourceTier.COMPANY_DISCLOSURE
    assert "via BSE" in src.publisher


# --- live calls (opt-in only) ------------------------------------------------

_LIVE_ENABLED = os.environ.get("DEALIQ_ALLOW_LIVE_INGESTION") == "1"


@pytest.mark.live_ingestion
@pytest.mark.skipif(not _LIVE_ENABLED, reason="set DEALIQ_ALLOW_LIVE_INGESTION=1 on a host with real internet access")
def test_nse_adapter_live_fetch_smoke():
    adapter = NSEAnnouncementAdapter()
    results = adapter.fetch("BIKAJI", date(2024, 1, 1), date(2024, 12, 31))
    assert isinstance(results, list)


@pytest.mark.live_ingestion
@pytest.mark.skipif(not _LIVE_ENABLED, reason="set DEALIQ_ALLOW_LIVE_INGESTION=1 on a host with real internet access")
def test_bse_adapter_live_fetch_smoke():
    adapter = BSEAnnouncementAdapter()
    results = adapter.fetch("543253", date(2024, 1, 1), date(2024, 12, 31))
    assert isinstance(results, list)
