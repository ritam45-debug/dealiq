"""LangGraph skeleton for the 10-agent deal-analysis pipeline.

Only two nodes are actually implemented this phase: `research` and
`company_intelligence` — the two named in the Phase 4 plan ("at least
Research + Company Intelligence Q&A using real Gemini calls"). The other
eight are honest stubs: each records an `agent_trace` entry with
status="not_implemented" and leaves its DealContext field untouched, rather
than fabricating a financial_analyst_notes / valuation_notes / etc. string
that would look like real agent output. Wiring them up is later Phase 4/5/6
work (docs/ARCHITECTURE.md §5).

Every node that does call an LLM builds its prompt from only what's already
in DealContext or fetched here via deterministic calls (get_store(),
search_similar_chunks()) — never lets the model introduce a figure that
isn't already backed by a stored observation or a retrieved document chunk.
"""

from __future__ import annotations

from datetime import datetime, timezone

from langgraph.graph import END, StateGraph

from app.repositories.seed_store import get_store
from app.services.agents.llm import LLMCallFailed, LLMClient, LLMUnavailable, get_llm_client
from app.services.agents.state import AGENT_NAMES, AgentRunRecord, Citation, DealContext
from app.services.deals import DealNotFound, build_deal_view
from app.services.documents.retrieval import RetrievedChunk, search_similar_chunks
from app.services.documents.storage import DocumentsUnavailable
from app.services.embeddings.gemini import EmbeddingsCallFailed, EmbeddingsUnavailable

RESEARCH_SYSTEM_PROMPT = (
    "You are the Research agent in an M&A deal-intelligence platform. You write a short, "
    "neutral research brief about a deal using ONLY the deal facts and known data limitations "
    "given to you below. Never state a financial figure that was not given to you verbatim. "
    "If something is unknown or not yet loaded, say so plainly rather than estimating it. "
    "Keep it to 3-5 sentences."
)

QA_SYSTEM_PROMPT = (
    "You are the Company Intelligence agent. Answer the user's question using ONLY the "
    "document excerpts given below, each labeled with its page number. Cite the page number(s) "
    "you used inline, like (p. 3). If the excerpts don't contain the answer, say so plainly — "
    "never guess or use outside knowledge."
)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _record(agent: str, status: str, started_at: datetime, detail: str | None = None) -> AgentRunRecord:
    return AgentRunRecord(agent=agent, status=status, started_at=started_at, finished_at=_now(), detail=detail)


def _stub_node(agent_name: str):
    """A graph node for an agent not yet implemented. Appends a trace entry
    and returns state unchanged — never writes placeholder narrative text
    into the field a real implementation would eventually populate."""

    def node(state: DealContext) -> dict:
        started = _now()
        return {"agent_trace": state.agent_trace + [_record(agent_name, "not_implemented", started, "Not implemented in this phase — see docs/ARCHITECTURE.md §5.")]}

    return node


def research_node(state: DealContext, llm: LLMClient | None = None) -> dict:
    started = _now()
    try:
        llm = llm or get_llm_client()
        store = get_store()
        view = build_deal_view(store, state.deal_id, as_of=state.as_of)
        facts = (
            f"Deal: {view.deal.name}\n"
            f"Announced: {view.deal.announced_on}\n"
            f"As of: {state.as_of}\n"
            f"Known data limitations:\n" + "\n".join(f"- {l}" for l in view.limitations)
        )
        brief = llm.complete(RESEARCH_SYSTEM_PROMPT, facts)
        return {
            "research_brief": brief,
            "research_provenance": "AI_GENERATED",
            "agent_trace": state.agent_trace + [_record("research", "ok", started)],
        }
    except DealNotFound as e:
        return {"agent_trace": state.agent_trace + [_record("research", "error", started, str(e))]}
    except (LLMUnavailable, LLMCallFailed) as e:
        return {"agent_trace": state.agent_trace + [_record("research", "error", started, str(e))]}


def company_intelligence_node(state: DealContext, llm: LLMClient | None = None) -> dict:
    started = _now()
    if not state.qa_question:
        # No question asked this run — this agent is a Q&A agent, not a pipeline
        # step that always has something to say. Record it as skipped, not run.
        return {"agent_trace": state.agent_trace + [_record("company_intelligence", "not_implemented", started, "No qa_question set on this run.")]}

    try:
        llm = llm or get_llm_client()
        chunks: list[RetrievedChunk] = search_similar_chunks(state.qa_question, top_k=5, company_id=None)
        if not chunks:
            return {
                "qa_answer": "No relevant document excerpts were found to answer this question.",
                "qa_citations": [],
                "qa_provenance": "AI_GENERATED",
                "agent_trace": state.agent_trace + [_record("company_intelligence", "ok", started, "No matching chunks.")],
            }
        context = "\n\n".join(f"[p. {c.page_number}] {c.content}" for c in chunks)
        prompt = f"Question: {state.qa_question}\n\nDocument excerpts:\n{context}"
        answer = llm.complete(QA_SYSTEM_PROMPT, prompt)
        citations = [
            Citation(document_id=c.document_id, file_name=c.file_name, page_number=c.page_number, similarity=c.similarity)
            for c in chunks
        ]
        return {
            "qa_answer": answer,
            "qa_citations": citations,
            "qa_provenance": "AI_GENERATED",
            "agent_trace": state.agent_trace + [_record("company_intelligence", "ok", started)],
        }
    except (DocumentsUnavailable, EmbeddingsUnavailable, EmbeddingsCallFailed, LLMUnavailable, LLMCallFailed) as e:
        return {"agent_trace": state.agent_trace + [_record("company_intelligence", "error", started, str(e))]}


def build_deal_graph():
    """Compile the 10-node skeleton graph. Real nodes: research,
    company_intelligence. Everything else is a stub — see module docstring."""
    graph = StateGraph(DealContext)

    graph.add_node("origination", _stub_node("origination"))
    graph.add_node("research", research_node)
    graph.add_node("company_intelligence", company_intelligence_node)
    graph.add_node("financial_analyst", _stub_node("financial_analyst"))
    graph.add_node("valuation", _stub_node("valuation"))
    graph.add_node("synergy", _stub_node("synergy"))
    graph.add_node("risk", _stub_node("risk"))
    graph.add_node("structuring", _stub_node("structuring"))
    graph.add_node("devils_advocate", _stub_node("devils_advocate"))
    graph.add_node("investment_committee", _stub_node("investment_committee"))

    graph.set_entry_point("origination")
    for i in range(len(AGENT_NAMES) - 1):
        graph.add_edge(AGENT_NAMES[i], AGENT_NAMES[i + 1])
    graph.add_edge(AGENT_NAMES[-1], END)

    return graph.compile()
