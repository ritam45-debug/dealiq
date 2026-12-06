from datetime import date

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from app.core.config import get_settings
from app.core.db import check_database
from app.models.deal import Company
from app.models.deal import DealView
from app.models.provenance import Source
from app.models.screening import ScreeningResult
from app.repositories.seed_store import get_store
from app.services.deals import DealNotFound, build_deal_view
from app.services.modules import MODULES, ModuleInfo
from app.services.screening import SCREENING_FILE_STEM, run_screen

router = APIRouter(prefix="/api/v1")


class ScreenRequest(BaseModel):
    mandate: str


@router.get("/health")
def health() -> dict:
    s = get_settings()
    store = get_store()
    return {
        "status": "ok",
        "app": s.app_name,
        "version": s.version,
        "environment": s.env,
        "components": {
            "api": "ok",
            "database": check_database(),
            "llm": "configured" if s.llm_configured else "not_configured",
            "data_store": {
                "status": "ok",
                "backend": "postgres" if s.database_configured else "seed_json",
                "deals": len(store.deals),
                "observations": len(store.observations),
                "sources": len(store.sources),
            },
        },
    }


@router.get("/modules", response_model=list[ModuleInfo])
def modules() -> list[ModuleInfo]:
    return MODULES


@router.get("/deals")
def list_deals() -> list[dict]:
    store = get_store()
    return [
        {
            "id": d.id,
            "name": d.name,
            "announced_on": d.announced_on,
            "status": d.status,
            "acquirer": store.companies[d.acquirer_id].short_name,
            "target": store.companies[d.target_id].short_name,
        }
        for d in store.deals.values()
    ]


@router.get("/deals/{deal_id}", response_model=DealView)
def get_deal(
    deal_id: str,
    as_of: date | None = Query(
        default=None,
        description="Point-in-time date. Omit for the deal-date view (announcement date).",
    ),
) -> DealView:
    try:
        return build_deal_view(get_store(), deal_id, as_of)
    except DealNotFound:
        raise HTTPException(status_code=404, detail=f"Deal '{deal_id}' not found")


@router.get("/sources", response_model=list[Source])
def list_sources() -> list[Source]:
    return sorted(get_store().sources.values(), key=lambda s: (s.tier, s.published_on))


@router.get("/origination/universe")
def origination_universe() -> dict:
    """The current screening universe and why it's that size — transparency on
    scope, not a claim of market coverage."""
    store = get_store()
    universe_ids = {"bikaji", "prataap-snacks", "mrs-bectors"}
    companies = [store.companies[cid] for cid in universe_ids if cid in store.companies]
    return {
        "companies": [Company.model_validate(c) for c in companies],
        "notes": store.notes.get(SCREENING_FILE_STEM, []),
    }


@router.post("/origination/screen", response_model=ScreeningResult)
def origination_screen(body: ScreenRequest) -> ScreeningResult:
    if not body.mandate.strip():
        raise HTTPException(status_code=422, detail="mandate must not be empty")
    return run_screen(get_store(), body.mandate)
