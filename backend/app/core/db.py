"""Database connectivity. Phase 1 only checks the connection; repositories move
to Postgres in Phase 2."""

import logging

from app.core.config import get_settings

log = logging.getLogger("dealiq.db")


def check_database() -> dict:
    s = get_settings()
    if not s.database_configured:
        return {"status": "not_configured", "detail": "DATABASE_URL not set; serving seed data (read-only)."}
    try:
        import psycopg

        with psycopg.connect(s.database_url.get_secret_value(), connect_timeout=3) as conn:
            with conn.cursor() as cur:
                cur.execute("select count(*) from information_schema.tables where table_schema = 'public'")
                (tables,) = cur.fetchone()
        return {"status": "connected", "public_tables": tables}
    except Exception as exc:  # never leak the connection string
        log.warning("Database check failed: %s", type(exc).__name__)
        return {"status": "error", "detail": type(exc).__name__}
