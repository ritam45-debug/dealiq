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
    assert statuses["financial_analyst"] == "not_implemented"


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
