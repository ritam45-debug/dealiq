"""Shared, typed state threaded through the LangGraph deal-analysis graph.

Every agent reads and writes this one Pydantic model — agents exchange
structured JSON only (docs/ARCHITECTURE.md §5), never free-form side
channels. Any text an agent produces is narrative/explanation; it is
written here as AI_GENERATED and never substitutes for a stored observation
or a deterministic calculation elsewhere in the app.
"""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, Field

# The 10 agents, in the order they run in the skeleton graph (graph.py).
# "Company Intelligence" sits right after Research because it answers
# document-grounded questions that Research may need; the rest follows the
# pipeline in docs/ARCHITECTURE.md's diagram, with Devil's Advocate critiquing
# Structuring's output before Investment Committee decides.
AGENT_NAMES: list[str] = [
    "origination",
    "research",
    "company_intelligence",
    "financial_analyst",
    "valuation",
    "synergy",
    "risk",
    "structuring",
    "devils_advocate",
    "investment_committee",
]


class AgentRunRecord(BaseModel):
    """One row of what will persist to the `agent_runs` table (§4). Kept
    here as the in-memory trace during a graph run; the API layer is
    responsible for actually writing it to Postgres."""

    agent: str
    status: str  # "ok" | "not_implemented" | "error"
    started_at: datetime
    finished_at: datetime | None = None
    detail: str | None = None  # error message, or a one-line note for "not_implemented"


class Citation(BaseModel):
    """A single page-grounded citation backing an agent's answer — always
    traceable to a real document/page, never a page number the LLM guessed."""

    document_id: str
    file_name: str
    page_number: int
    similarity: float


class DealContext(BaseModel):
    """The graph's shared state. Every field an agent hasn't run yet is left
    at its default (None / empty list) rather than populated with a guess —
    an untouched field is how a caller tells "this agent hasn't run" apart
    from "this agent ran and found nothing"."""

    deal_id: str
    as_of: date

    # Research agent output
    research_brief: str | None = None
    research_provenance: str | None = None  # always "AI_GENERATED" once research_brief is set

    # Company Intelligence (RAG Q&A) — only runs if qa_question is set on input
    qa_question: str | None = None
    qa_answer: str | None = None
    qa_citations: list[Citation] = Field(default_factory=list)
    qa_provenance: str | None = None

    # Remaining pipeline agents — not implemented in this skeleton (see graph.py);
    # left as None/empty rather than populated with placeholder text.
    financial_analyst_notes: str | None = None
    valuation_notes: str | None = None
    synergy_notes: str | None = None
    risk_notes: str | None = None
    structuring_notes: str | None = None
    devils_advocate_notes: str | None = None
    investment_committee_recommendation: str | None = None

    agent_trace: list[AgentRunRecord] = Field(default_factory=list)
