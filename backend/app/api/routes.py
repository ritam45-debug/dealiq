from datetime import date

from fastapi import APIRouter, HTTPException, Query

from app.core.config import get_settings
from app.core.db import check_database
from app.models.deal import DealView
from app.models.provenance import Source
from app.repositories.seed_store import get_store
from app.services.deals import DealNotFound, build_deal_view
from app.services.modules import MODULES, ModuleInfo

router = APIRouter(prefix="/api/v1")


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
            "seed_store": {
                "status": "ok",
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
