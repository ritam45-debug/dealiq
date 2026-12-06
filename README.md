# DEALIQ — AI-Powered M&A Deal Intelligence Platform

*Intelligence Behind Every Deal.*

DEALIQ helps analysts originate, value, stress-test and decide on acquisitions. Every number shows where it came from, and every deal can be viewed as of any date so that later information can't leak into a past decision.

**Status: Phase 1 (Foundation) complete.** See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) for the full design and the phase plan.

| Works today | Arrives in |
|---|---|
| Overview workspace for the Tata Consumer – Capital Foods case study, built on Tata Consumer's own Reg 30 filing | — |
| Point-in-time control: deal-date view (12 Jan 2024) vs any later date | — |
| Provenance badges (Verified / Reported / Calculated / Estimated / AI-generated) with source tier and page | — |
| Deterministic EV/Revenue and growth calculations with formulas and input lineage | — |
| Source registry, dark/light theme, custom accent, crore/million number format | — |
| Postgres/Supabase schema with pgvector, provenance guards and an immutable assumption audit trail | — |
| Data ingestion (NSE/BSE/EDGAR), screening | Phase 2 |
| Ratio engine, DCF, comparables, precedents | Phase 3 |
| Document RAG, LangGraph agents | Phase 4 |
| Synergies, risk, structuring, EPS accretion/dilution, Devil's Advocate | Phase 5 |
| Investment Committee memo | Phase 6 |

---

## Repository layout

```
dealiq/
├── backend/                 FastAPI service (Python 3.12+)
│   ├── app/
│   │   ├── api/             REST routes (/api/v1/...)
│   │   ├── core/            config, DB check, rate limiting
│   │   ├── models/          Pydantic models (provenance, deals)
│   │   ├── repositories/    seed store (Postgres repositories in Phase 2)
│   │   ├── services/        deal views, module registry, finance/ engine
│   │   └── data/            version-controlled, sourced seed data
│   ├── scripts/seed_db.py   loads seed data into Postgres/Supabase
│   └── tests/               pytest suite
├── frontend/                Next.js 15 + TypeScript + Tailwind 4 + Recharts
│   └── src/{app,components,lib}
├── supabase/migrations/     SQL schema
├── docs/ARCHITECTURE.md
├── CLAUDE.md                conventions for AI-assisted development
└── README.md
```

## Prerequisites

- Python 3.12 or newer (developed on 3.13)
- Node.js 20 or newer (developed on 22) and npm
- Optional: a Supabase project, or local Postgres 15+ with the `pgvector` extension

## Run locally

**1. Backend** (terminal 1)

```bash
cd backend
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env               # optional; defaults work without a database
uvicorn app.main:app --reload --port 8000
```

Check it: <http://localhost:8000/api/v1/health> and interactive docs at <http://localhost:8000/docs>.

**2. Frontend** (terminal 2)

```bash
cd frontend
npm install
cp .env.example .env.local
npm run dev
```

Open <http://localhost:3000>.

Without `DATABASE_URL` the API serves the read-only seed data in `backend/app/data/`. The header shows "Seed data (no database)" so this is never mistaken for a live database.

## Database (optional in Phase 1)

**Supabase:** create a project, open the SQL editor, run `supabase/migrations/0001_initial_schema.sql`, then put the connection string (Project Settings → Database → URI) in `backend/.env` as `DATABASE_URL` and seed:

```bash
cd backend && python -m scripts.seed_db
```

**Local Postgres:**

```bash
createdb dealiq
psql dealiq -f supabase/migrations/0001_initial_schema.sql
DATABASE_URL=postgresql://localhost/dealiq python -m scripts.seed_db
```

The health endpoint then reports `database: connected`. In Phase 1 the API still reads from the seed store; repositories move to Postgres in Phase 2.

## Tests and checks

```bash
cd backend && pytest -q                          # 21 tests
cd frontend && npm run typecheck && npm run lint && npm run build
```

The backend suite covers the finance functions against hand-calculated reference values, point-in-time filtering (including a check that no post-announcement date appears anywhere in the deal-date response), seed-data integrity rules, API endpoints and rate limiting.

## Environment variables

| Variable | Where | Required | Purpose |
|---|---|---|---|
| `DATABASE_URL` | backend | No (Phase 1) | Postgres / Supabase connection string |
| `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY` | backend | Phase 2 | Storage + auth |
| `ANTHROPIC_API_KEY` | backend | Phase 4 | AI agents |
| `DEALIQ_CORS_ORIGINS` | backend | No | Allowed frontend origins |
| `DEALIQ_RATE_LIMIT_PER_MINUTE` | backend | No | Per-client request limit (default 120) |
| `NEXT_PUBLIC_API_BASE_URL` | frontend | Yes | Backend URL |

Secrets live only in `backend/.env` (git-ignored). The frontend receives nothing but the API URL.

## Data policy

- Figures are never invented. A missing input is shown as a known gap, with the reason.
- A figure can be marked **Verified** only if its source is a regulatory filing (tier 1) or official company disclosure (tier 2). This is enforced in Python on load and by a database trigger.
- Every figure has a publication date; the deal-date view hides anything published after the announcement.
- Capital Foods figures are stored against Capital Foods and are never mixed with Tata Consumer consolidated numbers.

## Deployment (not done in Phase 1)

Planned: frontend on Vercel (root `frontend/`), backend on Render (`uvicorn app.main:app --host 0.0.0.0 --port $PORT`, root `backend/`), database on Supabase. This needs a GitHub repository, Supabase, Vercel and Render accounts and, from Phase 4, an Anthropic API key.
