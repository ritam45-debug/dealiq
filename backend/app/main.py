import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router
from app.core.config import get_settings
from app.core.ratelimit import RateLimitMiddleware
from app.repositories.seed_store import get_store


def create_app() -> FastAPI:
    settings = get_settings()
    logging.basicConfig(level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    # Fail fast at startup if seed data is malformed or cites a missing source.
    get_store()

    app = FastAPI(
        title=f"{settings.app_name} API",
        description=settings.tagline,
        version=settings.version,
    )
    app.add_middleware(RateLimitMiddleware, limit_per_minute=settings.rate_limit_per_minute)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["*"],
    )
    app.include_router(router)

    @app.get("/health", include_in_schema=False)
    def root_health() -> dict:
        return {"status": "ok"}

    return app


app = create_app()
