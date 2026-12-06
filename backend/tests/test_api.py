from fastapi.testclient import TestClient

from app.main import create_app
from app.services.modules import MODULES

client = TestClient(create_app())


def test_health_reports_components_without_secrets():
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["components"]["seed_store"]["deals"] >= 1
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
