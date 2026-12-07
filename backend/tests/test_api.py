import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.services.modules import MODULES

client = TestClient(create_app())


def test_health_reports_components_without_secrets():
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["components"]["data_store"]["deals"] >= 1
    assert body["components"]["database"]["status"] in {"not_configured", "connected", "error"}
    assert "postgresql://" not in r.text and "postgres://" not in r.text


def test_modules_cover_all_eight_plus_shell_pages():
    r = client.get("/api/v1/modules")
    assert r.status_code == 200
    numbers = sorted(m["number"] for m in r.json() if m["number"] is not None)
    assert numbers == list(range(1, 9))
    assert len(r.json()) == len(MODULES) == 11


def test_deal_endpoint_default_is_deal_date_view():
    r = client.get("/api/v1/deals/tcpl-capital-foods-2024")
    assert r.status_code == 200
    body = r.json()
    assert body["as_of"] == "2024-01-12"
    assert body["is_deal_date_view"] is True


def test_deal_endpoint_as_of_and_errors():
    assert client.get("/api/v1/deals/tcpl-capital-foods-2024?as_of=2026-12-06").json()["is_deal_date_view"] is False
    assert client.get("/api/v1/deals/does-not-exist").status_code == 404
    assert client.get("/api/v1/deals/tcpl-capital-foods-2024?as_of=not-a-date").status_code == 422


def test_sources_sorted_by_tier():
    tiers = [s["tier"] for s in client.get("/api/v1/sources").json()]
    assert tiers == sorted(tiers)


def test_rate_limit_returns_429():
    from fastapi import FastAPI

    from app.core.ratelimit import RateLimitMiddleware

    app = FastAPI()
    app.add_middleware(RateLimitMiddleware, limit_per_minute=2)

    @app.get("/x")
    def x():
        return {}

    c = TestClient(app)
    assert [c.get("/x").status_code for _ in range(3)] == [200, 200, 429]


def test_agents_run_endpoint_executes_graph_and_mocked_llm(monkeypatch):
    """Exercises POST /agents/run over real HTTP with a mocked LLM client
    (no live Gemini call, per the sandbox network restriction), confirming
    the research agent runs, stub agents are honestly marked, and the
    response shape matches what the frontend will consume."""
    from app.services.agents import graph as agent_graph

    class _FakeLLM:
        def complete(self, system_prompt, user_prompt):
            return "Mocked research brief."

    monkeypatch.setattr(agent_graph, "get_llm_client", lambda: _FakeLLM())

    r = client.post("/api/v1/agents/run", json={"deal_id": "tcpl-capital-foods-2024"})
    assert r.status_code == 200
    body = r.json()
    assert body["research_brief"] == "Mocked research brief."
    assert body["research_provenance"] == "AI_GENERATED"
    assert body["qa_answer"] is None
    agents_run = [t["agent"] for t in body["agent_trace"]]
    assert agents_run == [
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
    statuses = {t["agent"]: t["status"] for t in body["agent_trace"]}
    assert statuses["research"] == "ok"
    assert statuses["company_intelligence"] == "not_implemented"
    assert statuses["financial_analyst"] == "ok"
    assert statuses["valuation"] == "ok"
    assert body["financial_analyst_notes"] == "Mocked research brief."
    assert body["financial_analyst_provenance"] == "AI_GENERATED"
    assert body["valuation_notes"] == "Mocked research brief."
    assert body["valuation_provenance"] == "AI_GENERATED"


def test_agents_run_endpoint_unknown_deal_records_error_not_500(monkeypatch):
    from app.services.agents import graph as agent_graph

    class _FakeLLM:
        def complete(self, system_prompt, user_prompt):
            return "unused"

    monkeypatch.setattr(agent_graph, "get_llm_client", lambda: _FakeLLM())

    r = client.post("/api/v1/agents/run", json={"deal_id": "does-not-exist"})
    assert r.status_code == 200
    statuses = {t["agent"]: t["status"] for t in r.json()["agent_trace"]}
    assert statuses["research"] == "error"


def test_intelligence_ask_rejects_empty_question():
    r = client.post("/api/v1/intelligence/ask", json={"question": "   "})
    assert r.status_code == 422


def test_intelligence_ask_no_matching_chunks_returns_honest_answer(monkeypatch):
    from app.services.agents import graph as agent_graph

    monkeypatch.setattr(agent_graph, "search_similar_chunks", lambda *a, **k: [])

    r = client.post("/api/v1/intelligence/ask", json={"question": "What was FY24 revenue?"})
    assert r.status_code == 200
    body = r.json()
    assert "no relevant document excerpts" in body["answer"].lower()
    assert body["citations"] == []


def test_intelligence_ask_returns_cited_answer(monkeypatch):
    from app.services.agents import graph as agent_graph
    from app.services.documents.retrieval import RetrievedChunk

    chunk = RetrievedChunk(
        document_id="doc-1",
        file_name="filing.pdf",
        page_number=3,
        chunk_index=0,
        content="Revenue grew 12% YoY.",
        similarity=0.91,
    )
    monkeypatch.setattr(agent_graph, "search_similar_chunks", lambda *a, **k: [chunk])

    class _FakeLLM:
        def complete(self, system_prompt, user_prompt):
            assert "Revenue grew 12% YoY" in user_prompt
            return "Revenue grew 12% YoY (p. 3)."

    monkeypatch.setattr(agent_graph, "get_llm_client", lambda: _FakeLLM())

    r = client.post("/api/v1/intelligence/ask", json={"question": "How did revenue grow?"})
    assert r.status_code == 200
    body = r.json()
    assert body["answer"] == "Revenue grew 12% YoY (p. 3)."
    assert body["provenance"] == "AI_GENERATED"
    assert body["citations"] == [
        {"document_id": "doc-1", "file_name": "filing.pdf", "page_number": 3, "similarity": 0.91}
    ]


def test_intelligence_ask_upstream_failure_returns_502(monkeypatch):
    from app.services.agents import graph as agent_graph
    from app.services.documents.retrieval import RetrievedChunk
    from app.services.agents.llm import LLMCallFailed

    chunk = RetrievedChunk(document_id="d", file_name="f.pdf", page_number=1, chunk_index=0, content="x", similarity=0.5)
    monkeypatch.setattr(agent_graph, "search_similar_chunks", lambda *a, **k: [chunk])

    class _FailingLLM:
        def complete(self, system_prompt, user_prompt):
            raise LLMCallFailed("boom")

    monkeypatch.setattr(agent_graph, "get_llm_client", lambda: _FailingLLM())

    r = client.post("/api/v1/intelligence/ask", json={"question": "anything"})
    assert r.status_code == 502


def test_agents_run_with_synergy_and_structuring_assumptions(monkeypatch):
    """Confirms the new Phase 5/6 assumption fields flow through the API
    into real deterministic calculations, end to end over HTTP."""
    from app.services.agents import graph as agent_graph

    class _FakeLLM:
        def complete(self, system_prompt, user_prompt):
            return "narrative"

    monkeypatch.setattr(agent_graph, "get_llm_client", lambda: _FakeLLM())

    body = {
        "deal_id": "tcpl-capital-foods-2024",
        "synergy_assumptions": {
            "cost_synergies_annual": 100,
            "revenue_synergies_annual": 50,
            "revenue_synergy_margin": 0.4,
            "ramp_schedule": [0.5, 1.0],
            "tax_rate": 0.25,
            "discount_rate": 0.10,
        },
        "structuring_assumptions": {
            "acquirer_net_income": 1000,
            "acquirer_shares_outstanding": 500,
            "target_net_income": 100,
            "cash_consideration": 800,
            "financing_rate": 0.08,
            "tax_rate": 0.25,
            "pretax_synergies_annual": 40,
        },
    }
    r = client.post("/api/v1/agents/run", json=body)
    assert r.status_code == 200
    data = r.json()
    assert data["synergy_provenance"] == "ESTIMATED"
    assert data["synergy_result"]["present_value"] == pytest.approx(40.909091 + 74.380165, rel=1e-5)
    assert data["structuring_provenance"] == "ESTIMATED"
    assert data["structuring_result"]["accretion_dilution_pct"] == pytest.approx(0.082)
    statuses = {t["agent"]: t["status"] for t in data["agent_trace"]}
    assert statuses["synergy"] == "ok"
    assert statuses["structuring"] == "ok"
    assert statuses["risk"] == "ok"
    assert statuses["devils_advocate"] == "ok"
    assert statuses["investment_committee"] == "ok"
    assert data["risk_notes"] == "narrative"
    assert data["devils_advocate_notes"] == "narrative"
    assert data["investment_committee_recommendation"] == "narrative"


def test_agents_run_bad_synergy_assumptions_is_422():
    r = client.post(
        "/api/v1/agents/run",
        json={"deal_id": "tcpl-capital-foods-2024", "synergy_assumptions": {"cost_synergies_annual": "not a number"}},
    )
    assert r.status_code == 422


def test_agents_run_with_risk_assumptions_computes_real_score(monkeypatch):
    from app.services.agents import graph as agent_graph

    class _FakeLLM:
        def complete(self, system_prompt, user_prompt):
            return "narrative"

    monkeypatch.setattr(agent_graph, "get_llm_client", lambda: _FakeLLM())

    body = {
        "deal_id": "tcpl-capital-foods-2024",
        "risk_assumptions": {
            "deal_value": 1000,
            "items": [
                {"name": "Regulatory delay", "category": "Regulatory", "probability": 0.2, "impact_amount": 1000},
                {"name": "Integration failure", "category": "Operational", "probability": 0.5, "impact_amount": 200},
            ],
        },
    }
    r = client.post("/api/v1/agents/run", json=body)
    assert r.status_code == 200
    data = r.json()
    assert data["risk_score_provenance"] == "CALCULATED"
    assert data["risk_score"]["total_expected_loss"] == pytest.approx(300.0)
    assert data["risk_score"]["overall_severity"] == "critical"


def test_agents_run_with_financial_analysis_assumptions_computes_real_anomalies_and_forecast(monkeypatch):
    from app.services.agents import graph as agent_graph

    class _FakeLLM:
        def complete(self, system_prompt, user_prompt):
            return "narrative"

    monkeypatch.setattr(agent_graph, "get_llm_client", lambda: _FakeLLM())

    body = {
        "deal_id": "tcpl-capital-foods-2024",
        "financial_analysis_assumptions": {
            "yoy_series": [{"metric": "revenue", "periods": ["FY23", "FY24"], "values": [100.0, 200.0]}],
            "yoy_threshold": 0.30,
            "forecast_metric": "revenue",
            "forecast_values": [100.0, 110.0, 120.0, 130.0],
            "forecast_periods_ahead": 2,
        },
    }
    r = client.post("/api/v1/agents/run", json=body)
    assert r.status_code == 200
    data = r.json()
    assert data["anomaly_flags_provenance"] == "CALCULATED"
    assert len(data["anomaly_flags"]) == 1
    assert data["anomaly_flags"][0]["kind"] == "yoy_growth"
    assert data["forecast_provenance"] == "ESTIMATED"
    assert data["forecast_result"]["forecasted_values"] == pytest.approx([140.0, 150.0])


def test_agents_run_with_synergy_scenarios_and_integration_costs(monkeypatch):
    from app.services.agents import graph as agent_graph

    class _FakeLLM:
        def complete(self, system_prompt, user_prompt):
            return "narrative"

    monkeypatch.setattr(agent_graph, "get_llm_client", lambda: _FakeLLM())

    body = {
        "deal_id": "tcpl-capital-foods-2024",
        "synergy_assumptions": {
            "cost_synergies_annual": 100,
            "revenue_synergies_annual": 50,
            "revenue_synergy_margin": 0.4,
            "ramp_schedule": [0.5, 1.0],
            "tax_rate": 0.25,
            "discount_rate": 0.10,
            "integration_costs": [40, 10],
        },
        "synergy_scenarios": [
            {
                "name": "Conservative",
                "cost_synergies_annual": 50,
                "revenue_synergies_annual": 0,
                "revenue_synergy_margin": 0,
                "ramp_schedule": [1.0],
                "tax_rate": 0.25,
                "discount_rate": 0.10,
            },
            {
                "name": "Base",
                "cost_synergies_annual": 100,
                "revenue_synergies_annual": 50,
                "revenue_synergy_margin": 0.4,
                "ramp_schedule": [0.5, 1.0],
                "tax_rate": 0.25,
                "discount_rate": 0.10,
            },
        ],
    }
    r = client.post("/api/v1/agents/run", json=body)
    assert r.status_code == 200
    data = r.json()
    assert data["synergy_provenance"] == "ESTIMATED"
    assert data["synergy_result"]["total_integration_cost_after_tax"] == pytest.approx(37.5)
    assert data["synergy_result"]["net_after_tax_undiscounted"] == pytest.approx(97.5)
    assert data["synergy_scenario_provenance"] == "ESTIMATED"
    assert [s["name"] for s in data["synergy_scenario_results"]] == ["Conservative", "Base"]
