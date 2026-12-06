# DEALIQ — Technical Architecture

*Intelligence Behind Every Deal.*

Status: **Phase 1 (Foundation)**. This document describes the target architecture and marks what exists today.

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
│   ├─ ingestion/  → source adapters (NSE, BSE, SEC EDGAR, FRED)    │
│   │                + provenance validation          (Phase 2)     │
│   ├─ documents/  → PyMuPDF / pdfplumber / OCR, chunking (Phase 4) │
│   └─ agents/     → LangGraph graph, 10 agents       (Phase 4/5)   │
│  core/           → config, logging, rate limit, security          │
│  repositories/   → data access (seed store now, Postgres Phase 2) │
└───────────────┬──────────────────────────────┬───────────────────┘
                │ SQL (psycopg)                │ HTTPS
┌───────────────▼────────────────┐   ┌─────────▼──────────────────┐
│ Supabase Postgres 15+          │   │ Anthropic API (Phase 4)    │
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
| 1 | Deal Origination | `/origination` | `services/screening` | 2 |
| 2 | Company Intelligence | `/intelligence` | `services/documents`, RAG | 4 |
| 3 | Financial Analysis | `/analysis` | `services/finance/ratios` | 3 |
| 4 | Valuation Centre | `/valuation` | `services/finance/{dcf,cca,pta}` | 3 |
| 5 | Synergy Analysis | `/synergies` | `services/finance/synergies` | 5 |
| 6 | Risk Intelligence | `/risk` | `services/risk` | 5 |
| 7 | Deal Structuring | `/structuring` | `services/finance/accretion` | 5 |
| 8 | Investment Committee | `/committee` | `services/agents/committee` | 6 |
| — | Data Sources | `/data-sources` | `api/provenance` | 1 ✅ (registry) |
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
- `documents` + `document_chunks` (pgvector `embedding vector(1024)`) — RAG store with page numbers for citation.
- `agent_runs` — orchestration log: agent, status, retries, inputs/outputs JSON, confidence, human-review flag.

Point-in-time helper: `financial_observations_as_of(deal_id, as_of date)` returns only rows with `published_on <= as_of`.

---

## 5. Multi-agent architecture (Phase 4–6)

LangGraph state graph with a shared, typed `DealContext` (Pydantic). Agents exchange structured JSON only.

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

Nothing is deployed in Phase 1. Deployment needs: a GitHub repo, a Supabase project, Render + Vercel accounts, and (Phase 4) an Anthropic API key.
