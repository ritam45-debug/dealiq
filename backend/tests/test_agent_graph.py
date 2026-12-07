"""Tests for app.services.agents.graph — the 10-agent LangGraph skeleton.

Node functions are tested directly with an injected mock LLMClient (not
through get_llm_client(), which would need a real-or-blocked network call —
see docs/ARCHITECTURE.md §5b). The full compiled graph is also exercised
end-to-end with get_llm_client and search_similar_chunks monkeypatched, to
prove the wiring itself (10 nodes, correct edges, state threading) works.
"""

from datetime import date
from unittest.mock import MagicMock

import pytest

from app.services.agents.graph import build_deal_graph, company_intelligence_node, research_node
from app.services.agents.llm import LLMCallFailed, LLMUnavailable
from app.services.agents.state import AGENT_NAMES, Citation, DealContext
from app.services.deals import DealNotFound
from app.services.documents.retrieval import RetrievedChunk
from app.services.documents.storage import DocumentsUnavailable

REAL_DEAL_ID = "tcpl-capital-foods-2024"


def _base_state(**overrides) -> DealContext:
    fields = {"deal_id": REAL_DEAL_ID, "as_of": date(2026, 12, 7)}
    fields.update(overrides)
    return DealContext(**fields)


# --------------------------------------------------------------------------
# research_node
# --------------------------------------------------------------------------


def test_research_node_success_with_mocked_llm():
    mock_llm = MagicMock()
    mock_llm.complete.return_value = "This is a neutral research brief about the deal."
    state = _base_state()

    result = research_node(state, llm=mock_llm)

    assert result["research_brief"] == "This is a neutral research brief about the deal."
    assert result["research_provenance"] == "AI_GENERATED"
    assert len(result["agent_trace"]) == 1
    assert result["agent_trace"][0].agent == "research"
    assert result["agent_trace"][0].status == "ok"
    # The prompt sent to the LLM must be built from real deal facts, not invented ones.
    sent_prompt = mock_llm.complete.call_args[0][1]
    assert "Tata Consumer" in sent_prompt or REAL_DEAL_ID in sent_prompt or "Capital Foods" in sent_prompt


def test_research_node_unknown_deal_records_error_not_crash():
    mock_llm = MagicMock()
    state = _base_state(deal_id="not-a-real-deal")

    result = research_node(state, llm=mock_llm)

    assert result["agent_trace"][0].status == "error"
    mock_llm.complete.assert_not_called()


def test_research_node_llm_failure_records_error_not_crash():
    mock_llm = MagicMock()
    mock_llm.complete.side_effect = LLMCallFailed("network blocked")
    state = _base_state()

    result = research_node(state, llm=mock_llm)

    assert result["agent_trace"][0].status == "error"
    assert "network blocked" in result["agent_trace"][0].detail


# --------------------------------------------------------------------------
# company_intelligence_node
# --------------------------------------------------------------------------


def test_company_intelligence_node_skipped_without_question():
    mock_llm = MagicMock()
    state = _base_state()  # qa_question not set

    result = company_intelligence_node(state, llm=mock_llm)

    assert result["agent_trace"][0].status == "not_implemented"
    mock_llm.complete.assert_not_called()


def test_company_intelligence_node_answers_with_citations(monkeypatch):
    mock_llm = MagicMock()
    mock_llm.complete.return_value = "The EBITDA margin was 15.28% (p. 2)."
    fake_chunks = [
        RetrievedChunk(document_id="doc-1", file_name="tcpl_q4.pdf", page_number=2, chunk_index=0, content="EBITDA was Rs 2,323 crore.", similarity=0.91),
    ]
    monkeypatch.setattr("app.services.agents.graph.search_similar_chunks", lambda *a, **k: fake_chunks)

    state = _base_state(qa_question="What was the EBITDA margin?")
    result = company_intelligence_node(state, llm=mock_llm)

    assert result["qa_answer"] == "The EBITDA margin was 15.28% (p. 2)."
    assert result["qa_provenance"] == "AI_GENERATED"
    assert len(result["qa_citations"]) == 1
    assert result["qa_citations"][0].page_number == 2
    assert result["qa_citations"][0].document_id == "doc-1"
    # The retrieved chunk's real content must have reached the prompt.
    sent_prompt = mock_llm.complete.call_args[0][1]
    assert "2,323" in sent_prompt
    assert "p. 2" in sent_prompt


def test_company_intelligence_node_no_matching_chunks(monkeypatch):
    mock_llm = MagicMock()
    monkeypatch.setattr("app.services.agents.graph.search_similar_chunks", lambda *a, **k: [])

    state = _base_state(qa_question="Something with no matches")
    result = company_intelligence_node(state, llm=mock_llm)

    assert "No relevant document excerpts" in result["qa_answer"]
    assert result["qa_citations"] == []
    mock_llm.complete.assert_not_called()  # never asks the LLM to answer from nothing


def test_company_intelligence_node_handles_documents_unavailable(monkeypatch):
    mock_llm = MagicMock()

    def raise_unavailable(*a, **k):
        raise DocumentsUnavailable("no database configured")

    monkeypatch.setattr("app.services.agents.graph.search_similar_chunks", raise_unavailable)

    state = _base_state(qa_question="Any question")
    result = company_intelligence_node(state, llm=mock_llm)

    assert result["agent_trace"][0].status == "error"
    assert "no database configured" in result["agent_trace"][0].detail


# --------------------------------------------------------------------------
# build_deal_graph — structural + end-to-end wiring
# --------------------------------------------------------------------------


def test_build_deal_graph_has_all_ten_agent_nodes():
    compiled = build_deal_graph()
    node_names = set(compiled.get_graph().nodes.keys()) - {"__start__", "__end__"}
    assert node_names == set(AGENT_NAMES)


def test_build_deal_graph_runs_end_to_end_with_mocked_llm(monkeypatch):
    monkeypatch.setattr("app.services.agents.graph.get_llm_client", lambda: MagicMock(complete=MagicMock(return_value="mocked output")))
    monkeypatch.setattr("app.services.agents.graph.search_similar_chunks", lambda *a, **k: [])

    compiled = build_deal_graph()
    initial = DealContext(deal_id=REAL_DEAL_ID, as_of=date(2026, 12, 7), qa_question="What happened?")
    result = compiled.invoke(initial)

    # research ran for real (mocked LLM), company_intelligence had a question but no chunks found
    assert result["research_brief"] == "mocked output"
    assert result["research_provenance"] == "AI_GENERATED"
    assert "No relevant document excerpts" in result["qa_answer"]

    # All 10 agents left a trace entry, in order, and the 8 unimplemented ones
    # left their DealContext fields untouched (no fabricated narrative).
    trace_agents = [r.agent for r in result["agent_trace"]]
    assert trace_agents == AGENT_NAMES
    assert result.get("financial_analyst_notes") is None
    assert result.get("valuation_notes") is None
    assert result.get("investment_committee_recommendation") is None
    stub_statuses = {r.agent: r.status for r in result["agent_trace"] if r.agent not in ("research", "company_intelligence")}
    assert all(status == "not_implemented" for status in stub_statuses.values())


def test_build_deal_graph_handles_research_failure_without_crashing_rest(monkeypatch):
    monkeypatch.setattr("app.services.agents.graph.get_llm_client", lambda: MagicMock(complete=MagicMock(side_effect=LLMCallFailed("blocked"))))
    monkeypatch.setattr("app.services.agents.graph.search_similar_chunks", lambda *a, **k: [])

    compiled = build_deal_graph()
    initial = DealContext(deal_id=REAL_DEAL_ID, as_of=date(2026, 12, 7))
    result = compiled.invoke(initial)

    trace_by_agent = {r.agent: r.status for r in result["agent_trace"]}
    assert trace_by_agent["research"] == "error"
    assert result.get("research_brief") is None
    # The rest of the graph still ran to completion rather than aborting.
    assert len(result["agent_trace"]) == len(AGENT_NAMES)
