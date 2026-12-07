from datetime import date

from fastapi import APIRouter, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel

from app.core.config import get_settings
from app.core.db import check_database
from app.models.deal import Company
from app.models.deal import DealView
from app.models.provenance import Source
from app.models.screening import ScreeningResult
from app.repositories.seed_store import get_store
from app.services.deals import DealNotFound, build_deal_view
from app.services.documents.embedding_pipeline import embed_document_chunks
from app.services.documents.parsing import PdfParseError
from app.services.documents.retrieval import search_similar_chunks
from app.services.documents.storage import DocumentsUnavailable, InvalidUpload, get_document_chunks, ingest_pdf, list_documents
from app.services.embeddings.gemini import EmbeddingsCallFailed, EmbeddingsUnavailable
from app.services.agents.graph import build_deal_graph, company_intelligence_node
from app.services.agents.state import (
    DealContext,
    FinancialAnalysisAssumptions,
    RiskAssumptions,
    StructuringAssumptions,
    SynergyAssumptions,
    SynergyScenarioAssumptions,
)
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


@router.post("/documents")
async def upload_document(
    file: UploadFile,
    company_id: str | None = Form(default=None),
    deal_id: str | None = Form(default=None),
    source_id: str | None = Form(default=None),
) -> dict:
    """Upload a PDF, extract its text page-by-page, chunk it and store it.

    Requires a configured database (documents/document_chunks live only in
    Postgres — see app/services/documents/storage.py). Returns 503, not a
    fabricated success, if no database is configured.
    """
    file_bytes = await file.read()
    try:
        result = ingest_pdf(file_bytes, file.filename or "upload.pdf", company_id, deal_id, source_id)
    except DocumentsUnavailable as e:
        raise HTTPException(status_code=503, detail=str(e))
    except InvalidUpload as e:
        raise HTTPException(status_code=422, detail=str(e))
    except PdfParseError as e:
        raise HTTPException(status_code=422, detail=f"Could not parse PDF: {e}")
    return {
        "document_id": result.document_id,
        "file_name": result.file_name,
        "page_count": result.page_count,
        "chunk_count": result.chunk_count,
        "parse_status": result.parse_status,
        "sha256": result.sha256,
    }


@router.get("/documents")
def documents() -> list[dict]:
    try:
        return list_documents()
    except DocumentsUnavailable as e:
        raise HTTPException(status_code=503, detail=str(e))


@router.get("/documents/{document_id}/chunks")
def document_chunks(document_id: str) -> list[dict]:
    try:
        chunks = get_document_chunks(document_id)
    except DocumentsUnavailable as e:
        raise HTTPException(status_code=503, detail=str(e))
    if not chunks:
        raise HTTPException(status_code=404, detail=f"No chunks found for document '{document_id}' (unknown ID, or parsing produced no text)")
    return chunks


@router.post("/documents/{document_id}/embed")
def embed_document(document_id: str) -> dict:
    """Embed every not-yet-embedded chunk of a document with Gemini
    text-embedding-004. Idempotent — re-running only embeds what's still
    missing. Returns 503 if no database or no Gemini key is configured, and
    502 if the Gemini call itself fails (network, quota, auth)."""
    try:
        result = embed_document_chunks(document_id)
    except DocumentsUnavailable as e:
        raise HTTPException(status_code=503, detail=str(e))
    except EmbeddingsUnavailable as e:
        raise HTTPException(status_code=503, detail=str(e))
    except EmbeddingsCallFailed as e:
        raise HTTPException(status_code=502, detail=str(e))
    return {
        "document_id": result.document_id,
        "chunks_embedded": result.chunks_embedded,
        "chunks_already_embedded": result.chunks_already_embedded,
    }


@router.get("/intelligence/search")
def intelligence_search(
    q: str = Query(..., min_length=1),
    top_k: int = Query(default=5, ge=1, le=20),
    document_id: str | None = Query(default=None),
    company_id: str | None = Query(default=None),
) -> list[dict]:
    """RAG retrieval only — embeds the query and returns the most similar
    chunks with page numbers, for the Company Intelligence module. Does not
    call an LLM to generate an answer; that's a separate, later step so a
    broken answer-generation step never hides whether retrieval itself
    found anything real."""
    try:
        results = search_similar_chunks(q, top_k=top_k, document_id=document_id, company_id=company_id)
    except DocumentsUnavailable as e:
        raise HTTPException(status_code=503, detail=str(e))
    except EmbeddingsUnavailable as e:
        raise HTTPException(status_code=503, detail=str(e))
    except EmbeddingsCallFailed as e:
        raise HTTPException(status_code=502, detail=str(e))
    return [
        {
            "document_id": r.document_id,
            "file_name": r.file_name,
            "page_number": r.page_number,
            "chunk_index": r.chunk_index,
            "content": r.content,
            "similarity": round(r.similarity, 4),
        }
        for r in results
    ]


class AgentRunRequest(BaseModel):
    deal_id: str
    as_of: date | None = None
    qa_question: str | None = None
    financial_analysis_assumptions: FinancialAnalysisAssumptions | None = None
    synergy_assumptions: SynergyAssumptions | None = None
    synergy_scenarios: list[SynergyScenarioAssumptions] | None = None
    risk_assumptions: RiskAssumptions | None = None
    structuring_assumptions: StructuringAssumptions | None = None


@router.post("/agents/run")
def run_agents(req: AgentRunRequest) -> dict:
    """Invokes the 10-agent LangGraph skeleton for a deal. Research, Company
    Intelligence Q&A, Risk, Devil's Advocate and Investment Committee run
    for real (Gemini + the deterministic deal view / pgvector retrieval).
    Synergy and Structuring also run for real, but only compute a number
    when the caller supplies synergy_assumptions / structuring_assumptions —
    without them they record 'not_implemented' rather than guessing a
    run-rate, ramp or financing structure on the caller's behalf.
    financial_analyst and valuation remain honest stubs (see
    docs/ARCHITECTURE.md §5). A node failure (LLM unavailable, deal not
    found, a bad assumption) is recorded in agent_trace as an 'error' and
    does not stop the rest of the graph, so this endpoint returns 200 with
    the trace showing exactly what ran."""
    as_of = req.as_of or date.today()
    state = DealContext(
        deal_id=req.deal_id,
        as_of=as_of,
        qa_question=req.qa_question,
        financial_analysis_assumptions=req.financial_analysis_assumptions,
        synergy_assumptions=req.synergy_assumptions,
        synergy_scenarios=req.synergy_scenarios,
        risk_assumptions=req.risk_assumptions,
        structuring_assumptions=req.structuring_assumptions,
    )
    graph = build_deal_graph()
    result = graph.invoke(state)
    return {
        "deal_id": req.deal_id,
        "as_of": as_of.isoformat(),
        "research_brief": result.get("research_brief"),
        "research_provenance": result.get("research_provenance"),
        "qa_answer": result.get("qa_answer"),
        "qa_provenance": result.get("qa_provenance"),
        "qa_citations": [c.model_dump() for c in result.get("qa_citations") or []],
        "financial_analyst_notes": result.get("financial_analyst_notes"),
        "financial_analyst_provenance": result.get("financial_analyst_provenance"),
        "anomaly_flags": (
            [f.model_dump() for f in result["anomaly_flags"]] if result.get("anomaly_flags") else None
        ),
        "anomaly_flags_provenance": result.get("anomaly_flags_provenance"),
        "forecast_result": (result["forecast_result"].model_dump() if result.get("forecast_result") else None),
        "forecast_provenance": result.get("forecast_provenance"),
        "valuation_notes": result.get("valuation_notes"),
        "valuation_provenance": result.get("valuation_provenance"),
        "synergy_result": (result["synergy_result"].model_dump() if result.get("synergy_result") else None),
        "synergy_notes": result.get("synergy_notes"),
        "synergy_provenance": result.get("synergy_provenance"),
        "synergy_scenario_results": (
            [r.model_dump() for r in result["synergy_scenario_results"]] if result.get("synergy_scenario_results") else None
        ),
        "synergy_scenario_provenance": result.get("synergy_scenario_provenance"),
        "risk_score": (result["risk_score"].model_dump() if result.get("risk_score") else None),
        "risk_score_provenance": result.get("risk_score_provenance"),
        "risk_notes": result.get("risk_notes"),
        "risk_provenance": result.get("risk_provenance"),
        "structuring_result": (result["structuring_result"].model_dump() if result.get("structuring_result") else None),
        "structuring_notes": result.get("structuring_notes"),
        "structuring_provenance": result.get("structuring_provenance"),
        "devils_advocate_notes": result.get("devils_advocate_notes"),
        "devils_advocate_provenance": result.get("devils_advocate_provenance"),
        "investment_committee_recommendation": result.get("investment_committee_recommendation"),
        "investment_committee_provenance": result.get("investment_committee_provenance"),
        "requires_human_review": result.get("requires_human_review", False),
        "agent_trace": [
            {
                "agent": t.agent,
                "status": t.status,
                "started_at": t.started_at.isoformat(),
                "finished_at": t.finished_at.isoformat() if t.finished_at else None,
                "detail": t.detail,
            }
            for t in result.get("agent_trace") or []
        ],
    }


class IntelligenceAskRequest(BaseModel):
    question: str


@router.post("/intelligence/ask")
def intelligence_ask(req: IntelligenceAskRequest) -> dict:
    """Document Q&A only — runs just the Company Intelligence agent (pgvector
    retrieval + cited LLM answer), with no deal context required. Separate
    from /agents/run because asking a question about uploaded documents
    shouldn't require picking a deal first; the full 10-agent pipeline is
    for deal-level runs where Research also needs a deal_id."""
    question = req.question.strip()
    if not question:
        raise HTTPException(status_code=422, detail="question must not be empty")
    # deal_id is unused by this node; a placeholder keeps DealContext's
    # required field satisfied without implying this question is about any
    # particular deal.
    state = DealContext(deal_id="_ad_hoc_document_question", as_of=date.today(), qa_question=question)
    result = company_intelligence_node(state)
    trace = result.get("agent_trace") or []
    detail = trace[0].detail if trace else None
    status = trace[0].status if trace else "error"
    if status == "error":
        raise HTTPException(status_code=502, detail=detail or "Company Intelligence agent failed.")
    return {
        "question": question,
        "answer": result.get("qa_answer"),
        "provenance": result.get("qa_provenance"),
        "citations": [c.model_dump() for c in result.get("qa_citations") or []],
    }
