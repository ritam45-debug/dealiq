# DEALIQ — Technical Architecture

*Intelligence Behind Every Deal.*

Status: **Phase 2 (Financial Data Foundation)**. This document describes the target architecture and marks what exists today.

---

## 1. Design principles

1. **Numbers come from code, words come from the LLM.** Every financial figure is produced by a deterministic, unit-tested Python function or read from a stored, sourced observation. LLM agents explain, critique and summarise; they never originate a figure.
2. **Provenance is a column, not a footnote.** Every financial value carries a provenance class (`VERIFIED`, `CALCULATED`, `ESTIMATED`, `AI_GENERATED`) plus source URL, period, currency, unit and retrieval date. The UI renders this badge next to every number.
3. **Point-in-time discipline.** Every observation has a `published_on` date. Deal-date analysis (`as_of` = announcement date) can only read observations published on or before that date. This is enforced in the query layer, not left to convention.
4. **Empty beats fake.** If a data point is unavailable, the UI shows an explicit "not available" state with the reason. No placeholder figures.
5. **Modular by business domain.** Each of the eight modules is an independent backend service + frontend route that shares the deal context.

---

## 2. System overview

```
┌──────────────────────────── Browser ────────────────────────────┐
│ Next.js 15 (App Router) · TypeScript · Tailwind · Recharts       │
│ Theme engine (dark/light/custom accent) · Provenance badges      │
└───────────────┬──────────────────────────────────────────────────┘
                │ REST/JSON (NEXT_PUBLIC_API_BASE_URL)
┌───────────────▼──────────────────────────────────────────────────┐
│ FastAPI (Python 3.12+) · Pydantic v2                              │
│                                                                   │
│  api/            → routers per module (/api/v1/...)               │
│  services/       → business logic                                 │
│   ├─ finance/    → deterministic engine: ratios, DCF, CCA, PTA,   │
│   │                synergies, accretion/dilution   (Phase 3/5)    │
│   ├─ ingestion/  → NSE, BSE adapters ✅ (parsing only — live     │
│   │                calls unverified, §4a); SEC EDGAR, FRED later │
│   ├─ screening/  → Deal Origination mandate parsing ✅ (Phase 2) │
│   ├─ documents/  → PyMuPDF / pdfplumber / OCR, chunking (Phase 4) │
│   └─ agents/     → LangGraph graph, 10 agents       (Phase 4/5)   │
│  core/           → config, logging, rate limit, security          │
│  repositories/   → seed store (always) + Postgres ✅ when         │
│                    DATABASE_URL set — same interface, §4a        │
└───────────────┬──────────────────────────────┬───────────────────┘
                │ SQL (psycopg)                │ HTTPS
┌───────────────▼────────────────┐   ┌─────────▼──────────────────┐
│ Supabase Postgres 15+          │   │ Gemini API (Phase 4)       │
│ · relational deal/financial DB │   │ Official data sources      │
│ · pgvector for RAG embeddings  │   │ (NSE/BSE/EDGAR/FRED/...)   │
│ · Storage bucket for documents │   └────────────────────────────┘
│ · Auth + Row Level Security    │
└────────────────────────────────┘
```

---

## 3. Module map

| # | Module | Route | Backend service | Phase |
|---|--------|-------|-----------------|-------|
| — | Overview | `/` | `api/overview` | 1 ✅ |
| 1 | Deal Origination | `/origination` | `services/screening` | 2 ✅ (foundation) |
| 2 | Company Intelligence | `/intelligence` | `services/documents`, RAG | 4 |
| 3 | Financial Analysis | `/analysis` | `services/finance/ratios` | 3 |
| 4 | Valuation Centre | `/valuation` | `services/finance/{dcf,cca,pta}` | 3 |
| 5 | Synergy Analysis | `/synergies` | `services/finance/synergies` | 5 |
| 6 | Risk Intelligence | `/risk` | `services/risk` | 5 |
| 7 | Deal Structuring | `/structuring` | `services/finance/accretion` | 5 |
| 8 | Investment Committee | `/committee` | `services/agents/committee` | 6 |
| — | Data Sources | `/data-sources` | `api/provenance` | 1 ✅ (registry), 2 ✅ (NSE/BSE adapters, parsing only) |
| — | Settings | `/settings` | client-side | 1 ✅ |

The module registry lives in one place (`backend/app/services/modules.py`) and is served at `GET /api/v1/modules`; the frontend navigation reads the same IDs, so status shown in the UI matches what the backend actually implements.

---

## 4. Data model (summary)

Full DDL: `supabase/migrations/0001_initial_schema.sql`.

- `companies` — legal entity master (listed or private, exchange codes, CIN/CIK).
- `sources` — every document or URL we rely on, with `source_tier` (1 = regulatory filing … 4 = secondary) and publication date.
- `financial_observations` — one row per (company, metric, period, basis). Mandatory provenance columns. `consolidated` vs `standalone` basis is explicit — essential for keeping Capital Foods subsidiary numbers separate from Tata Consumer consolidated figures.
- `deals` + `deal_parties` + `deal_events` — transaction record and its timeline (announcement, completion, tranche purchases).
- `assumptions` + `assumption_changes` — every editable model input, with an append-only audit trail.
- `documents` + `document_chunks` (pgvector `embedding vector(768)`) — RAG store with page numbers for citation. 768 matches Gemini's `text-embedding-004`; if the embedding model changes, this column's dimension must change with it (a new migration, not an edit of 0001).
- `agent_runs` — orchestration log: agent, status, retries, inputs/outputs JSON, confidence, human-review flag.

Point-in-time helper: `financial_observations_as_of(deal_id, as_of date)` returns only rows with `published_on <= as_of`.

Phase 2 addition (`0002_dataset_notes_and_limitations.sql`): `deal_limitations` and `dataset_notes` carry the narrative, non-numeric gaps the seed-store JSON files already express (a deal's documented limitations; a whole dataset's scope disclaimer, e.g. the Deal Origination screening universe's "this is not a market screen" note) so the Postgres-backed repository doesn't lose that part of the provenance story once a deal runs on a real database instead of the seed files.

### 4a. Two repositories, one interface, and what ingestion means right now

`app/repositories/seed_store.py` (`SeedStore`) and `app/repositories/postgres_store.py` (`PostgresStore`) both satisfy the `Store` protocol (`app/repositories/base.py`): same attributes, same integrity checks (a VERIFIED observation must cite a tier-1/2 source, a company must exist before anything references it), same failure mode (raise on load, don't serve bad data). `get_store()` returns `PostgresStore` when `DATABASE_URL` is set and `SeedStore` otherwise; every service calls `get_store()` and never imports a concrete class, so this is a config change, not a code change. `backend/scripts/seed_postgres.py` applies the migrations and loads `app/data/*.json` into a target database — that's how the current Postgres instance was populated and verified (`tests/test_postgres_store.py` runs the deal-view and screening logic against both stores side by side and asserts identical results).

Both stores are read-only and read their whole dataset into memory once per construction — fine at the current scale (a handful of companies, tens of observations), not yet query-scoped. That's a deliberate Phase 2 scope limit, not an oversight: moving to per-request queries is a later-phase change once the dataset outgrows comfortable memory size.

**NSE/BSE ingestion adapters exist but are unverified against live data.** `app/services/ingestion/{nse,bse}.py` implement a documented-schema parser (field names drawn from each exchange's publicly documented JSON, the same shape established open-source clients use) with pure, unit-tested `parse()` methods. The real `fetch_raw()` HTTP call has **not** been proven in this development environment: this sandbox's egress proxy rejects direct connections to `nseindia.com`, `bseindia.com` and `sec.gov` (confirmed by testing all three), and separately, fetching their JSON API endpoints directly was declined by the coding session's own safety classifier as unauthorized access. A `live_ingestion` pytest marker gates the real call and is skipped unless `DEALIQ_ALLOW_LIVE_INGESTION=1` is set on a host with normal internet access (the Render deployment, or a developer's own machine) — running that, and fixing whatever the real response shape gets wrong relative to the documented schema, is a prerequisite before pointing these adapters at anything beyond the hand-sourced seed data. SEC EDGAR and FRED adapters are not implemented yet, per the master prompt's own "NSE/BSE first" phase ordering.

**The Deal Origination screening universe is 3 companies, sourced by hand.** `app/data/screening_universe_fmcg_snacks.json` holds Bikaji Foods, Prataap Snacks and Mrs. Bectors — chosen to extend the Capital Foods case study's sector — with FY2024 revenue/EBITDA figures pulled directly from each company's own BSE/NSE-filed results release or investor presentation (tier-2, VERIFIED). This was built by fetching and reading the actual filings, not by the ingestion adapters above (which aren't live-verified yet). Bikaji carries no financial observations this phase: the only filing available gave rounded, spoken approximations on an earnings call ("close to Rs 391 crore") without stating consolidation basis, so nothing was loaded rather than risk a misleading number — it's excluded from any revenue/EBITDA-filtered result with that reason shown. Widening this universe is real future ingestion work, not a trivial data-entry task: each new company needs its own filing pulled and read the same way.

---

## 5. Multi-agent architecture (Phase 4–6)

LangGraph state graph with a shared, typed `DealContext` (Pydantic). Agents exchange structured JSON only.

### 5a. LLM provider

Default provider is **Gemini** (Google AI Studio — `GEMINI_API_KEY`, free tier), selected via `DEALIQ_LLM_PROVIDER=gemini` in `backend/app/core/config.py`. Anthropic's Claude API remains a supported alternate backend (`DEALIQ_LLM_PROVIDER=anthropic`) — the master prompt that seeded this project specified Claude; the switch to Gemini-by-default is a deliberate, documented deviation, made so the project can run without a paid key.

Provider access sits behind one interface (`app/services/agents/llm.py`, introduced in Phase 4) so agent code never calls a provider SDK directly:

```
get_llm_client(settings) -> LLMClient  # .complete(), .structured_output()
```

Practical differences to design around, not just swap a base URL for:
- **Rate limits.** Google AI Studio's free tier has low per-minute/per-day request caps — fine for development, but the orchestrator needs backoff/retry and a per-agent-run budget so one hung run doesn't exhaust the day's quota.
- **Structured output.** Gemini's JSON-schema-constrained output and function calling are not drop-in identical to Claude's tool_use; the agent output parser is written against Gemini's format first, with an adapter layer for Anthropic rather than one shared ad-hoc parser.
- **Embeddings.** Gemini's `text-embedding-004` is a separate call from the chat model and returns 768-dim vectors (see §4's `document_chunks` table). An embedding-provider swap means a new migration, not an in-place edit.

```
             ┌──────────── Orchestrator ────────────┐
             │                                      │
 Origination → Research → Financial Analyst → Valuation → Synergy → Risk → Structuring
                                                                              │
                                              Investment Committee ◄──────────┤
                                                       ▲                      │
                                                       └── Devil's Advocate ◄─┘
```

Rules enforced in code:
- Agents call **tools** (`compute_dcf`, `get_observations`, …) for every number; tool outputs are tagged `CALCULATED`/`VERIFIED`.
- The Devil's Advocate receives the same evidence but a separate system prompt and no access to the Committee's draft verdict until it has written its own critique.
- Human review checkpoints after Valuation and before the final Committee recommendation.

---

## 6. Security

- Secrets only in server-side env vars; frontend receives `NEXT_PUBLIC_API_BASE_URL` only.
- CORS allow-list from `DEALIQ_CORS_ORIGINS`.
- In-process rate limiting (Phase 1); move to Redis/edge limits on deployment.
- Supabase Auth + Row Level Security on every table (policies stubbed in migration; enabled in Phase 2 once auth is wired).
- Upload validation (MIME sniffing, size cap, PDF only) in Phase 4; documents stored in a private Supabase bucket, never in Git.

---

## 7. Deployment target

| Component | Host | Notes |
|-----------|------|-------|
| Frontend | Vercel | root dir `frontend/` |
| Backend | Render (web service) | `uvicorn app.main:app` |
| Database | Supabase | apply `supabase/migrations/*` |

Nothing is deployed in Phase 1. Deployment needs: a GitHub repo, a Supabase project, Render + Vercel accounts, and (Phase 4) a Gemini API key from Google AI Studio (or an Anthropic API key, if `DEALIQ_LLM_PROVIDER` is switched to `anthropic`).
