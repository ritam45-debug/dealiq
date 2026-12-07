# DEALIQ — AI-Powered M&A Deal Intelligence Platform

*Intelligence Behind Every Deal.*

DEALIQ helps analysts originate, value, stress-test and decide on acquisitions. Every number shows where it came from, and every deal can be viewed as of any date so that later information can't leak into a past decision.

**Status: Phases 1–6 built (foundation through Investment Committee); deepening each module (risk scoring, structuring balance sheet, anomaly detection, etc.) is in progress.** See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) for the full design and the phase plan.

| Works today | Arrives in |
|---|---|
| Overview workspace for the Tata Consumer – Capital Foods case study, built on Tata Consumer's own Reg 30 filing | — |
| Point-in-time control: deal-date view (12 Jan 2024) vs any later date | — |
| Provenance badges (Verified / Reported / Calculated / Estimated / AI-generated) with source tier and page | — |
| Deterministic EV/Revenue, YoY growth and EBITDA margin, with formulas and input lineage, grouped per-company so two companies' figures are never paired against each other | — |
| Full deterministic ratio engine (profitability, liquidity, leverage, efficiency, common-size, horizontal/trend) — unit-tested against hand-calculated reference values; wired wherever matching observations exist, including TCPL's now-loaded consolidated balance sheet (current/quick/cash ratio, debt-to-equity/assets, net-debt/EBITDA, asset turnover, receivable days — REPORTED, cross-validated across three independent secondary aggregators) | — |
| Deterministic DCF engine (CAPM cost of equity, WACC, FCFF, Gordon terminal value, sensitivity grid) and comparable-companies/precedent-transaction engine — both unit-tested against hand-calculated reference values | — |
| Financial Analysis (`/analysis`) and Valuation Centre (`/valuation`) real workspaces — show exactly which ratios/methods run on real sourced data vs which are built but blocked on unloaded inputs | — |
| Source registry, dark/light theme, custom accent, crore/million number format | — |
| Postgres/Supabase schema with pgvector, provenance guards and an immutable assumption audit trail | — |
| Deal Origination: rule-based mandate parsing, screened against 3 sourced FMCG companies, every candidate ranked by a deterministic weighted strategic-fit score (sector overlap, geography, revenue/margin proximity-to-band) rather than a bare keyword pass/fail (see [limits](docs/ARCHITECTURE.md#4a-two-repositories-one-interface-and-what-ingestion-means-right-now)) | — |
| Postgres-backed repository (same interface as the seed store; used automatically once `DATABASE_URL` is set) | — |
| NSE/BSE announcement adapters — parsing logic only; live calls unverified in this environment, see link above | — |
| Wider screening universe via verified NSE/BSE/SEC EDGAR ingestion | Phase 2 (ongoing) |
| Peer market EVs for CCA dated to the deal period, a multi-deal precedent set, DCF assumptions UI | Phase 3 (ongoing) |
| Document upload: PDF text extraction and page-aware chunking, stored in Postgres (`POST /api/v1/documents`) | — |
| Embeddings + pgvector similarity search (`GET /api/v1/intelligence/search`) | — |
| 10-agent LangGraph skeleton (`POST /api/v1/agents/run`): Research drafts a deal brief, Company Intelligence does RAG Q&A with page citations, Financial Analyst/Valuation narrate the real calculated metrics and name what's not wired; only Origination remains an honest stub | — |
| Company Intelligence frontend workspace (`/intelligence` — upload, index, ask-a-question with citations, `POST /api/v1/intelligence/ask`) | — |
| Segment & governance analysis | Phase 4 (ongoing) |
| Synergy PV engine + agent (with per-year integration costs and multi-scenario comparison), EPS accretion/dilution engine + agent, probability × impact risk-scoring engine + agent, pro forma balance sheet / ROIC / payback engine + agent (`POST /api/v1/agents/run` with `synergy_assumptions`/`synergy_scenarios`/`risk_assumptions`/`structuring_assumptions`) — deterministic engines unit-tested against hand-calculated references; only compute a number when the caller supplies assumptions | — |
| Devil's Advocate + Investment Committee agents (critique and synthesize whatever other agents actually ran, naming what's missing rather than inventing it); every IC recommendation is flagged `requires_human_review` and `/committee` shows a non-dismissible human-review banner for it | — |
| `/synergies`, `/risk`, `/structuring`, `/committee` frontend workspaces (editable assumptions with optional integration costs, editable risk list with expected-loss table, optional pro forma/ROIC/payback section, full-pipeline IC recommendation, all with a per-agent run trace) | — |
| Financial Analyst: deterministic YoY/ratio-threshold anomaly detection + simple linear-trend forecasting engine (`POST /api/v1/agents/run` with `financial_analysis_assumptions`) — unit-tested against hand-calculated reference values; `/analysis` frontend tool with editable series/threshold/forecast inputs, anomaly table with severity and a forecast card | — |
| Verified TCPL/Capital Foods balance sheet (unlocks liquidity/leverage ratios and CCA) | Phase 3 (ongoing) |

---

## Repository layout

```
dealiq/
├── backend/                 FastAPI service (Python 3.12+)
│   ├── app/
│   │   ├── api/             REST routes (/api/v1/...)
│   │   ├── core/            config, DB check, rate limiting
│   │   ├── models/          Pydantic models (provenance, deals)
│   │   ├── repositories/    seed store + Postgres store (same interface)
│   │   ├── services/        deal views, module registry,
│   │   │                    finance/ (ratios, DCF, comps — all pure & tested),
│   │   │                    screening (Deal Origination), ingestion (NSE/BSE)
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

## Database (optional, recommended from Phase 2)

**Supabase:** create a project, open the SQL editor, run both files in `supabase/migrations/` in order (`0001_initial_schema.sql`, then `0002_dataset_notes_and_limitations.sql`), then put the connection string (Project Settings → Database → URI) in `backend/.env` as `DATABASE_URL` and seed:

```bash
cd backend && python -m scripts.seed_db
```

**Local Postgres:**

```bash
createdb dealiq
psql dealiq -f supabase/migrations/0001_initial_schema.sql
psql dealiq -f supabase/migrations/0002_dataset_notes_and_limitations.sql
DATABASE_URL=postgresql://localhost/dealiq python -m scripts.seed_db
```

The health endpoint then reports `database: connected`, and `data_store.backend` switches from `seed_json` to `postgres` — `get_store()` (`app/repositories/seed_store.py`) picks the backend automatically from whether `DATABASE_URL` is set, so no other code changes. Without it, the API keeps serving the read-only seed store, which is why Postgres is optional rather than required.

## Tests and checks

```bash
cd backend && pytest -q                          # 302 tests (313 with DATABASE_URL set — see below)
cd frontend && npm run typecheck && npm run lint && npm run build
```

The backend suite covers the finance functions (ratios, DCF, comparables/precedents) against hand-calculated reference values, point-in-time filtering (including a check that no post-announcement date appears anywhere in the deal-date response, and that calculated metrics never pair one company's figures against another's), seed-data integrity rules, Deal Origination mandate parsing and screening, NSE/BSE adapter parsing (against synthetic schema fixtures — see [limits](docs/ARCHITECTURE.md#4a-two-repositories-one-interface-and-what-ingestion-means-right-now)), document parsing/chunking (against a real PDF built with reportlab), the embedding client (mocked — see §5a), pgvector retrieval (against a real Postgres, embeddings mocked), API endpoints and rate limiting. A handful of tests are gated and skipped unless their environment is present: `live_ingestion`-marked tests need `DEALIQ_ALLOW_LIVE_INGESTION=1` on a host with real internet access; `live_llm`-marked tests need `DEALIQ_ALLOW_LIVE_LLM=1`, similarly; everything in `test_postgres_store.py`, `test_document_ingestion.py` and `test_document_retrieval.py` needs `DATABASE_URL` pointing at a reachable Postgres with the pgvector extension.

## Environment variables

| Variable | Where | Required | Purpose |
|---|---|---|---|
| `DATABASE_URL` | backend | No | Postgres / Supabase connection string — switches the repository from the seed store to Postgres (see Database, above) |
| `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY` | backend | Phase 2+ | Storage + auth |
| `DEALIQ_LLM_PROVIDER` | backend | No (default `gemini`) | `gemini` or `anthropic` — see `docs/ARCHITECTURE.md` §5a |
| `GEMINI_API_KEY` | backend | Phase 4 (if using Gemini) | Embeddings (text-embedding-004) and AI agents |
| `DEALIQ_GEMINI_EMBEDDING_MODEL` | backend | No (default `text-embedding-004`) | Pinned separately from the generation model — changing it needs a new pgvector-dimension migration |
| `ANTHROPIC_API_KEY` | backend | Phase 4 (if `DEALIQ_LLM_PROVIDER=anthropic`) | AI agents |
| `DEALIQ_ALLOW_LIVE_INGESTION` | backend | No | Set to `1` to run the NSE/BSE live-call tests on a host with real internet access |
| `DEALIQ_ALLOW_LIVE_LLM` | backend | No | Set to `1` to run the real Gemini embedding-call test on a host with real internet access (see `docs/ARCHITECTURE.md` §5a — blocked in this project's own sandbox) |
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
