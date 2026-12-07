# DEALIQ — Technical Architecture

*Intelligence Behind Every Deal.*

Status: **Phase 3 (Financial Analysis & Valuation) complete; Phase 4 (Document Intelligence & AI Agents) starting**. This document describes the target architecture and marks what exists today.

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
| 2 | Company Intelligence | `/intelligence` | `services/documents`, `services/embeddings`, `services/agents` | 4 ✅ (foundation — upload/parse/chunk/embed/retrieve/ask, with a working frontend workspace; see §4c, §5b, §5c, §5d) |
| 3 | Financial Analysis | `/analysis` | `services/finance/ratios` | 3 ✅ (foundation — see §4b) |
| 4 | Valuation Centre | `/valuation` | `services/finance/{dcf,comps}` | 3 ✅ (foundation — see §4b) |
| 5 | Synergy Analysis | `/synergies` | `services/finance/synergies`, `services/agents` | 5 ✅ (foundation — PV engine + agent, with an editable-assumptions frontend; see §5e, §5g) |
| 6 | Risk Intelligence | `/risk` | `services/agents` | 5 ✅ (foundation — agent + frontend; no numeric scoring engine yet; see §5e, §5g) |
| 7 | Deal Structuring | `/structuring` | `services/finance/accretion_dilution`, `services/agents` | 5 ✅ (foundation — EPS accretion/dilution engine + agent, with an editable-assumptions frontend; see §5e, §5g) |
| 8 | Investment Committee | `/committee` | `services/agents` | 6 ✅ (foundation — Devil's Advocate + Investment Committee agents, with a full-pipeline frontend; see §5f, §5g) |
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

`app/repositories/seed_store.py` (`SeedStore`) and `app/repositories/postgres_store.py` (`PostgresStore`) both satisfy the `Store` protocol (`app/repositories/base.py`): same attributes, same integrity checks (a VERIFIED observation must cite a tier-1/2 source, a company must exist before anything references it), same failure mode (raise on load, don't serve bad data). `get_store()` returns `PostgresStore` when `DATABASE_URL` is set and `SeedStore` otherwise; every service calls `get_store()` and never imports a concrete class, so this is a config change, not a code change. `backend/scripts/seed_db.py` applies the migrations and upserts `app/data/*.json` (including `deal_limitations`/`dataset_notes`) into a target database via the validated `SeedStore` — that's how the current Postgres instance was populated and verified (`tests/test_postgres_store.py` runs the deal-view and screening logic against both stores side by side and asserts identical results).

Both stores are read-only and read their whole dataset into memory once per construction — fine at the current scale (a handful of companies, tens of observations), not yet query-scoped. That's a deliberate Phase 2 scope limit, not an oversight: moving to per-request queries is a later-phase change once the dataset outgrows comfortable memory size.

**NSE/BSE ingestion adapters exist but are unverified against live data.** `app/services/ingestion/{nse,bse}.py` implement a documented-schema parser (field names drawn from each exchange's publicly documented JSON, the same shape established open-source clients use) with pure, unit-tested `parse()` methods. The real `fetch_raw()` HTTP call has **not** been proven in this development environment: this sandbox's egress proxy rejects direct connections to `nseindia.com`, `bseindia.com` and `sec.gov` (confirmed by testing all three), and separately, fetching their JSON API endpoints directly was declined by the coding session's own safety classifier as unauthorized access. A `live_ingestion` pytest marker gates the real call and is skipped unless `DEALIQ_ALLOW_LIVE_INGESTION=1` is set on a host with normal internet access (the Render deployment, or a developer's own machine) — running that, and fixing whatever the real response shape gets wrong relative to the documented schema, is a prerequisite before pointing these adapters at anything beyond the hand-sourced seed data. SEC EDGAR and FRED adapters are not implemented yet, per the master prompt's own "NSE/BSE first" phase ordering.

**The Deal Origination screening universe is 3 companies, sourced by hand.** `app/data/screening_universe_fmcg_snacks.json` holds Bikaji Foods, Prataap Snacks and Mrs. Bectors — chosen to extend the Capital Foods case study's sector — with FY2024 revenue/EBITDA figures pulled directly from each company's own BSE/NSE-filed results release or investor presentation (tier-2, VERIFIED). This was built by fetching and reading the actual filings, not by the ingestion adapters above (which aren't live-verified yet). Bikaji carries no financial observations this phase: the only filing available gave rounded, spoken approximations on an earnings call ("close to Rs 391 crore") without stating consolidation basis, so nothing was loaded rather than risk a misleading number — it's excluded from any revenue/EBITDA-filtered result with that reason shown. Widening this universe is real future ingestion work, not a trivial data-entry task: each new company needs its own filing pulled and read the same way.

**Deal Origination ranks candidates by a deterministic weighted strategic-fit score, not just the keyword/boolean gate above.** `app/services/finance/strategic_fit.py` holds two small, independently tested pure functions: `proximity_score(value, floor, ceiling, tolerance)` turns a real observation and a mandated band into a continuous 0-1 "how close is this" figure — 1.0 inside the band, decaying linearly to 0 over a distance equal to the band's own width (or the stated bound itself, for a one-sided band) once outside it — and `compute_weighted_fit_score(criterion_scores, weights)` is a generic, domain-agnostic weighted sum (weights must sum to 1, every score must be in `[0, 1]`). `app/services/screening.py`'s `run_screen()` composes these per candidate using exactly the mandate dimensions that were actually specified — sector keyword overlap (fraction matched, not just any-match) and geography are always scored; revenue and EBITDA-margin proximity are included only when the mandate names that criterion, equal-weighted across whichever dimensions ended up active. A company missing the observation a mandate dimension needs scores 0 on that dimension (counted against it, not excluded from the average) — the same "say so, don't guess" discipline as everywhere else in the platform, just expressed as a real low number instead of a hard exclusion. The existing pass/fail gate still decides `matched` vs. `excluded`; `fit_score` or­ders each group afterward (matched primarily by fit score, excluded purely by fit score) so a close miss is visibly closer than a distant one. Tested against hand-calculated references for both functions (`tests/test_finance_strategic_fit.py`) and against the real screening universe for the composition (`tests/test_screening.py`).

### 4b. Phase 3 finance engines: what's deterministic-and-tested vs what's wired to real data

Three new pure-function modules under `app/services/finance/` do all Phase 3 arithmetic. None of them do I/O, call an LLM, or carry defaults that could silently stand in for a missing real figure — every function raises `ValueError` on an input that would produce a meaningless result (dividing by a non-positive base, a terminal growth rate at or above WACC, etc.) rather than returning `NaN`/`inf` or a guessed number.

- **`ratios.py`** — profitability (gross/EBITDA/net margin, ROE, ROA, ROCE), liquidity (current, quick, cash ratio), leverage (debt/equity, debt/assets, interest coverage, net-debt/EBITDA), efficiency (asset turnover, inventory/receivable/payable days, cash conversion cycle), and common-size/horizontal (trend) analysis. 34 unit tests, each checked against a value worked out by hand, not copied from the function.
- **`dcf.py`** — CAPM cost of equity, after-tax cost of debt, WACC, FCFF, Gordon-growth terminal value, discounting, the full enterprise-value build (with its PV-explicit/terminal-value/PV-terminal breakdown exposed, not just a single number), the equity-value bridge (net debt, minority interest, non-operating assets), and a WACC × terminal-growth sensitivity grid. 23 unit tests against hand-calculated values.
- **`comps.py`** — EV multiples and P/E from peer or precedent-deal observations, a median/mean peer-multiple summariser, an implied-EV calculator, and `ValuationRange`/`football_field` helpers for charting DCF, CCA and precedent-transaction ranges side by side. 17 unit tests against hand-calculated values.

**Wiring to real data is deliberately partial, and the gap is shown in the product rather than hidden.** `app/services/deals.py`'s `_calculated()` now groups every observation by `company_id` before computing anything — this fixed a real bug this phase introduced the conditions for: once TCPL (both parties share a 31 March fiscal year-end) had its own revenue/EBITDA observations loaded, a prior version of this function (which sorted *all* observations for *both* deal parties together by `period_end` and paired consecutive entries) would have paired one company's revenue against the other's, because their period-end dates tie. Grouping by company first — and additionally requiring `ev.company_id == company_id` before computing EV/Revenue — closes this; `test_calculated_metrics_never_mix_two_companies` guards it going forward.

With that fixed, what's actually live from real sourced TCPL figures (`case_tcpl_capital_foods.json`, both press releases tier-2 VERIFIED): revenue growth FY2023-24 (+10.32%, matching the press release's own stated "+10%") and EBITDA margin FY2023-24 (15.28%). A first attempt to source TCPL's balance sheet hit a real near-miss worth recording: an NSE iXBRL filing initially fetched as "the FY24 balance sheet" turned out, on inspection, to be dated 31 March **2025** — caught before any figure was used.

TCPL's consolidated balance sheet for FY2023-24 (and FY2022-23 current liabilities) is now loaded (`src-tcpl-balance-sheet-aggregators-fy24`, `provenance: REPORTED`, tier 4): the company's own primary filing (Integrated Annual Report FY2023-24, Consolidated Financial Statements at report page 438) is too large to retrieve in full in this environment, so these figures come from three independent secondary aggregators (Yahoo Finance, Stockopedia, Google Finance) used *only* because they are numerically consistent with each other to the rupee — Total Assets, Total Liabilities and Total Current Liabilities all match across all three, and Total Equity reconciles exactly as Total Assets − Total Liabilities. This is the same discipline the project already applied once this phase (the near-miss above): corroboration across independent sources, not a single unverified number. `_calculated()` (§4b above) was extended with `_liquidity_leverage_efficiency()`, matched on `period` exactly like the EBITDA-margin pairing — never "latest of each" — which now computes, live, for TCPL FY2023-24: current ratio (1.1996x), quick ratio (0.7523x), cash ratio (0.3747x), debt-to-equity (0.1694x), debt-to-assets (0.1054x), net-debt/EBITDA (0.2729x), asset turnover (0.5427x) and receivable days (21.53). `test_liquidity_ratios_computed_for_tcpl_fy24`, `test_leverage_ratios_computed_for_tcpl_fy24`, `test_efficiency_ratios_computed_for_tcpl_fy24` and `test_balance_sheet_ratios_never_mix_two_companies` guard the values and the company-separation discipline.

Still **not** computable for TCPL: interest coverage (needs interest expense, which none of the three aggregators carry), inventory days/payable days/cash conversion cycle (need cost of goods sold, not yet sourced), and ROE/ROA/ROCE (need net profit/PAT, not yet sourced). The Financial Analysis page (`/analysis`) shows this narrower remaining gap explicitly rather than silently omitting it.

The CCA and DCF engines are fully built and tested but have no live assumption/market-data wiring yet: CCA needs a market enterprise value or market capitalisation for the screening-universe peers (Prataap Snacks, Mrs. Bector's) *dated to the same period as the multiple it would combine with* — a search this phase found only current-day (2026) market quotes for these peers, and mixing a 2026 market cap with an FY2023-24 multiple would misstate the valuation date, so none were loaded (see `case_tcpl_capital_foods.json`'s limitations). DCF needs an explicit forecast, a WACC build-up and a terminal growth rate, which are legitimately analyst assumptions (`ESTIMATED` provenance, meant to be user-editable) rather than filed facts — the engine is ready for an assumptions UI, which is follow-up work. The one number the Valuation Centre page does show live is the Capital Foods precedent-transaction multiple (EV/Revenue 7.23x) that was already being computed for `/analysis`; it's labelled as a single data point, not a defensible precedent-transaction median.

### 4c. Phase 4, step 1: document ingestion (upload → parse → chunk → store)

`app/services/documents/parsing.py` is the pure half: `extract_pages()` opens a PDF with `pdfplumber` and returns one `PageText` per page, 1-indexed (page 1, not page 0 — citations must match how a human would actually point at the page), raising `PdfParseError` rather than returning an empty document for a file that can't be opened or has zero pages. `chunk_text()`/`chunk_pages()` split each page's text into overlapping chunks that prefer to break on a paragraph or sentence boundary, each chunk always tagged with the page number it came from — a citation in the Company Intelligence module can only be trusted if it points at a real page. Tested against a real PDF built with `reportlab` in the test itself (not a mock), plus edge cases (empty page, a single 10,000-character paragraph with no natural break, a corrupt file).

`app/services/documents/storage.py` is the stateful half: `ingest_pdf()` validates the upload is actually a PDF (checks the `%PDF-` header), saves the bytes to `backend/data/uploads/<sha256>.pdf` (a local-disk stand-in for Supabase Storage — real bucket upload isn't wired yet; `storage_path` in the `documents` table is currently a local filesystem path, not a Supabase URL), and persists `documents` + `document_chunks` rows in Postgres. **This only works with `DATABASE_URL` configured** — unlike financial observations, an uploaded PDF has no seed-mode JSON equivalent to fall back to, so calling it without a database raises `DocumentsUnavailable`, and the API returns `503` rather than a fabricated success. Re-uploading a file with the same content (same sha256) is idempotent: it returns the existing document rather than creating a duplicate row (the `documents.sha256 unique` constraint would reject it anyway, but the service checks first so this is a normal response, not a caught error).

API: `POST /api/v1/documents` (multipart upload: `file`, optional `company_id`/`deal_id`/`source_id` form fields — validated against the database if given), `GET /api/v1/documents` (list), `GET /api/v1/documents/{id}/chunks`. No frontend page yet for this — that's part of the Company Intelligence workspace build, still to come.

Embeddings and pgvector retrieval are now built on top of this — see §5b. A LangGraph agent now turns retrieval into a cited answer — see §5c. The `/intelligence` frontend page (upload, index, ask-a-question with citations) is built against this and `POST /api/v1/intelligence/ask`. Phase 4's remaining open item is Segment & governance analysis, deferred to a later phase.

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

### 5b. Embeddings + pgvector retrieval — what's built, and the network restriction that blocked live verification

`app/services/embeddings/gemini.py` wraps `google-genai`'s `embed_content()` behind a single function, `embed_texts(texts) -> list[list[float]]` — every other module (the embedding pipeline, retrieval) calls only this function, never the SDK directly, so the LLM boundary is one easily-mocked seam. It validates the response shape before trusting it: raises if Gemini returns a different number of vectors than texts sent, or a vector of the wrong dimension (guards against a future model/config change silently corrupting the `vector(768)` column), rather than inserting a malformed embedding. `app/services/documents/embedding_pipeline.py`'s `embed_document_chunks()` embeds whatever chunks of a document don't have an embedding yet, in batches, committing after each batch — idempotent, so re-running after a partial failure (quota, network) only pays for what's still missing. `app/services/documents/retrieval.py`'s `search_similar_chunks()` embeds a query and runs a cosine-distance nearest-neighbour query against the `document_chunks_embedding` hnsw index, joined back to `documents` for the file name, optionally filtered to one document or one company. New API: `POST /api/v1/documents/{id}/embed`, `GET /api/v1/intelligence/search?q=...`. Both return `503` (not a fabricated result) when no database or no Gemini key is configured, and the embed endpoint returns `502` if the Gemini call itself fails.

**A live Gemini call is blocked in this project's own development sandbox** — this was tested directly (`client.models.embed_content(...)`) with the real, configured `GEMINI_API_KEY`, and it fails with `403 Forbidden (agent proxy: no rule or network setting allows this host)`: the sandbox's egress allowlist does not include `generativelanguage.googleapis.com`. This is the same situation already documented for the NSE/BSE adapters in §4a — a network-layer restriction specific to this sandbox, not a problem with the code or the key. Three things were done instead of either faking success or leaving this untested:
1. **Every other layer was verified for real.** Postgres was brought up locally (with the pgvector extension present) and `embed_document_chunks()`/`search_similar_chunks()` were run against it with `embed_texts()` mocked to return deterministic fake vectors — this proves the SQL (vector literal formatting, the hnsw cosine-distance query, the join, the per-document and per-company filters, idempotency) is correct, independent of whether Gemini itself is reachable.
2. **The Gemini client's response-validation logic was verified with a mocked `google.genai.Client`** (dimension mismatch, count mismatch, missing API key, underlying exception passthrough) — `tests/test_embeddings_gemini.py`.
3. **A real, unmocked call is one environment variable away.** `tests/test_embeddings_gemini.py::test_embed_texts_live_call` is marked `live_llm` and skipped unless `DEALIQ_ALLOW_LIVE_LLM=1` — running it on a host without this sandbox's egress restriction (a normal cloud VM, a CI runner, or a developer's own machine) is what actually proves the API key is valid and the full path works end-to-end. This hasn't been run from inside this sandbox because it structurally cannot succeed here, not because it wasn't attempted.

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

### 5c. The 10-agent LangGraph skeleton — what's real, what's an honest stub

`app/services/agents/state.py` defines `DealContext`, the Pydantic model that is the graph's shared state (`deal_id`, `as_of`, the per-agent narrative fields listed in §5's diagram, plus `qa_question`/`qa_answer`/`qa_citations` for Company Intelligence Q&A, and `agent_trace: list[AgentRunRecord]` — every node appends one record with its own `status` ("ok" / "not_implemented" / "error") and timestamps, so a caller can see exactly what ran without guessing from which fields got filled in). `app/services/agents/graph.py`'s `build_deal_graph()` wires all 10 agents named in §5's diagram (plus Company Intelligence, listed separately since it answers document questions rather than sizing the deal) into a single linear `StateGraph(DealContext)`, in execution order `origination → research → company_intelligence → financial_analyst → valuation → synergy → risk → structuring → devils_advocate → investment_committee`.

Real nodes in this phase: `research_node`, `company_intelligence_node`, `financial_analyst_node`, `valuation_node`, `synergy_node`, `risk_node`, `structuring_node`, `devils_advocate_node`, `investment_committee_node` — every agent except `origination`, which stays a deliberate stub pending the strategic-fit scoring work (§5e's sibling entry in the roadmap). Each follows the same discipline: compute or fetch the real, deterministic number first (if there is one), then ask the LLM to narrate it, never the other way around.

- **`research_node`** builds a facts string from the existing, already-tested `build_deal_view()` (deal name, dates, `as_of`, and the data-limitation notes §4a's seed data already carries) and asks the LLM to draft a plain-language brief — the system prompt explicitly instructs it to use only the given facts and never invent a number. Output is tagged `research_provenance: "AI_GENERATED"`.
- **`company_intelligence_node`** answers `qa_question` (when one is given) by calling `search_similar_chunks()` from §5b, and — only if chunks were actually found, otherwise it returns a canned "no matching excerpts" answer without calling the LLM at all — asks the LLM to answer using only the retrieved chunks, each tagged with its page number, and to cite pages inline (`(p. 3)`). The chunks' `document_id`/`file_name`/`page_number`/`similarity` become structured `Citation` objects in the response, not just inline text, so the frontend can render real citation links rather than parsing prose.
- **`financial_analyst_node`** narrates the `CalculatedMetric` list `build_deal_view()` already produces (`ev_to_revenue_trailing`, `revenue_yoy_growth`, `ebitda_margin_calculated` — §4b/§4c) — it never recomputes a figure itself, and if the deal has no calculated metrics yet it says so plainly rather than describing the company from general knowledge. Tagged `financial_analyst_provenance: "AI_GENERATED"`. When the caller supplies `financial_analysis_assumptions` (a stated period series, ratio values/bounds, and/or a series to forecast), it additionally runs `app/services/finance/trend_analysis.py`'s deterministic engines before narrating: `detect_yoy_anomalies()` flags any period-over-period swing past a stated threshold (skipping, not erroring on, a non-positive prior-period base), `detect_ratio_threshold_anomalies()` flags a ratio outside a stated floor/ceiling band, and `linear_trend_forecast()` fits an OLS line through a stated series and extrapolates it. Flags are tagged `anomaly_flags_provenance: "CALCULATED"` (pure arithmetic on the analyst's own stated figures); a forecast is tagged `forecast_provenance: "ESTIMATED"` (a projection, never an observed fact) — the LLM is fed the already-computed flags/forecast as facts to restate, never asked to produce them itself. A bad input (mismatched series lengths, an unfittable single-point series) is caught as `ValueError` and recorded as a trace error without silently dropping to a guessed number.
- **`valuation_node`** narrates whatever reference valuation multiple is already computed (currently EV/Revenue) and explicitly names which valuation methods exist but aren't wired to real inputs for this deal yet (DCF needs a WACC build-up and FCFF forecast; CCA needs peer market EVs; a multi-deal precedent set needs more than one loaded transaction) — the system prompt forbids estimating a placeholder for any of them. Tagged `valuation_provenance: "AI_GENERATED"`.

`origination` is the one remaining **deliberate stub**: it appends an `agent_trace` record with `status: "not_implemented"` and writes nothing else — no placeholder narrative, no invented recommendation. This follows the same no-invented-numbers discipline as the finance engines: an agent that isn't built yet says so in the trace rather than returning plausible-sounding prose that looks finished. A node that errors (deal not found, LLM unavailable, a failed Gemini call, or — for Synergy/Risk/Structuring — a bad caller-supplied assumption) records `status: "error"` with a `detail` message instead of raising — the rest of the graph still runs to completion, so one agent's outage never blocks the others' trace from being visible.

API: `POST /api/v1/agents/run` — body `{deal_id, as_of?, qa_question?, financial_analysis_assumptions?, synergy_assumptions?, synergy_scenarios?, risk_assumptions?, structuring_assumptions?}`, returns `research_brief`/`research_provenance`, `qa_answer`/`qa_provenance`/`qa_citations`, `anomaly_flags`/`anomaly_flags_provenance`, `forecast_result`/`forecast_provenance`, and the full `agent_trace` (plus the Synergy/Risk/Structuring fields documented alongside their own engines). Always `200` (partial failure is a normal, visible graph outcome, not an HTTP error) unless the request body itself is malformed.

Verification: `tests/test_agent_llm.py` (provider dispatch, Gemini success/empty-response/exception paths, all against a mocked `google.genai.Client` — same "LLM boundary is one mockable seam" approach as §5b) and `tests/test_agent_graph.py` (both real nodes' success/empty/error paths with a mocked `LLMClient`, plus a structural test asserting the compiled graph's node set matches the 10 agent names, and an end-to-end invocation asserting `agent_trace` runs in the documented order with stub agents correctly marked `not_implemented`). The same sandbox network restriction documented in §5b applies here too — no live Gemini call from inside this sandbox — so these are all mocked-LLM tests; `tests/test_embeddings_gemini.py::test_embed_texts_live_call`'s `live_llm` marker is the one real-call path, and it covers the same underlying client this module uses.

### 5d. `POST /api/v1/intelligence/ask` and the Company Intelligence frontend workspace

Asking a question about an uploaded document doesn't need a deal picked first — `POST /api/v1/agents/run` requires a `deal_id` because Research needs one, but Company Intelligence Q&A doesn't. `intelligence_ask()` in `app/api/routes.py` calls `company_intelligence_node()` directly (not the full graph) with a placeholder `deal_id` the node never reads, so the frontend's document-Q&A flow stays decoupled from deal selection. It maps the node's own `agent_trace` entry back to an HTTP status: `200` with the cited answer on success, `502` with the node's own error detail if retrieval or the LLM call failed (so the same sandbox-blocked-Gemini message from §5b surfaces here too, not a generic failure), `422` for an empty question.

The `/intelligence` page (`frontend/src/app/intelligence/page.tsx`) is the Phase 4 Company Intelligence workspace: upload a PDF (`POST /api/v1/documents`), list what's uploaded (`GET /api/v1/documents`), index a document on demand (`POST /api/v1/documents/{id}/embed` — a button, not automatic, since embedding costs a Gemini call per chunk), then ask a question and see the cited answer with a provenance badge (`AI_GENERATED`) and a citation chip per source page. Verified end-to-end over real HTTP against a locally running Postgres: a real PDF built with `reportlab` was uploaded and listed correctly (`page_count: 2, chunk_count: 2`), and both `/documents/{id}/embed` and `/intelligence/ask` correctly returned the same sandbox-network `502` documented in §5b rather than a silent failure or a fabricated answer — confirming the whole chain (upload → list → index → ask) wires together correctly end to end, modulo the one external call this sandbox cannot make.

### 5e. Phase 5: Synergy, Risk and Structuring agents — deterministic engines, assumptions never assumed

Synergy and Structuring follow the same split as every other deterministic module in this codebase (§1's non-negotiable: "LLMs explain; code calculates"): a pure, unit-tested engine computes the number, and the agent only narrates it.

- **`app/services/finance/synergies.py`**: `compute_synergy_pv()` takes an annual cost-synergy run-rate, an annual revenue-synergy run-rate with its own margin (incremental revenue rarely drops straight to the bottom line), a per-year ramp schedule (fraction of run-rate realised each year), a tax rate and a discount rate — every one a named, required argument, never a hidden default — and returns a year-by-year after-tax PV breakdown. An optional `integration_costs` list (one-time transition/integration spend per year, same length as the ramp schedule, 0 where there's none) gets the same tax shield and discounting treatment and is netted against the synergies year by year, surfaced as `net_after_tax`/`total_integration_cost_after_tax`/`net_after_tax_undiscounted` alongside the existing totals. `compute_synergy_scenarios()` runs the same calculation across several named scenarios (e.g. "Conservative"/"Base"/"Aggressive") in one call for side-by-side comparison; a bad scenario's `ValueError` is re-raised with its name prefixed so the caller knows which one failed, and duplicate/empty scenario names are rejected up front. Tested against a hand-calculated reference for the base case, the integration-cost case, and the scenario comparison (`tests/test_finance_synergies.py`).
- **`app/services/finance/accretion_dilution.py`**: `compute_accretion_dilution()` implements the standard combination-accounting EPS walk — pro forma net income = acquirer NI + target NI + after-tax synergies − after-tax incremental financing cost on the cash consideration, divided by pro forma shares (acquirer shares + any newly issued) — against the acquirer's standalone EPS. Tested against a hand-calculated reference for both an accretive (cash-funded, synergy-assisted) and a dilutive (all-stock, no synergies) scenario (`tests/test_finance_accretion_dilution.py`).
- **`app/services/finance/pro_forma.py`**: three independent functions extending Structuring beyond EPS. `compute_pro_forma_balance_sheet()` combines acquirer + target book balance sheets under purchase accounting — goodwill plugs the gap between total consideration (cash + new equity issued) and the target's net identifiable assets, and the resulting pro forma equity is internally consistent with "acquirer equity + stock consideration issued" (verified directly in the test). `compute_roic()` is deliberately generic — NOPAT / invested capital — and takes invested capital as a direct, required argument rather than deriving one from the balance sheet, so the figure is always exactly what the caller meant by "invested capital," not a formula the agent silently chose on their behalf. `compute_payback_period()` is the simple (non-discounted) years to recoup a stated cash investment from a stated annual after-tax cash flow; a non-positive cash flow makes payback undefined and raises `ValueError` rather than returning `inf` or a negative figure. All three tested against hand-calculated references (`tests/test_finance_pro_forma.py`).

These engines only run inside the agent graph when the caller supplies the matching assumptions object (`SynergyAssumptions` / `StructuringAssumptions` on `DealContext`) — there is no seed-data fallback, because TCPL/Capital Foods' stored observations don't include net income, share counts or a financing structure for either company (see §4a's data limitations), and inventing one would violate the no-invented-numbers rule as badly as hand-writing a fake number into a fixture. Without assumptions, `synergy_node`/`structuring_node` record `"not_implemented"` with a plain explanation. When assumptions are given, the node computes the real number first, tags it `ESTIMATED` (or, for Structuring, `CALCULATED` if no synergy figure was fed in — the result inherits the least-certain input's class, and a pure accounting identity over stated figures is no less certain than the `ratios.py` engine already tagged `CALCULATED`), and only then asks the LLM to summarize the real numbers in prose — the system prompt explicitly forbids recomputing or restating a different figure.

`StructuringAssumptions.pro_forma` (a `ProFormaAssumptions` object, itself optional) layers the balance sheet/ROIC/payback calculations on top of the EPS result within the same `structuring_node` run: supplying it always computes the balance sheet (needs only acquirer/target book assets and liabilities plus the consideration mix already on `StructuringAssumptions`); ROIC additionally needs `combined_ebit` *and* `invested_capital` both supplied (either alone computes nothing — there's no number to pair with a lone input); payback additionally needs `annual_after_tax_cash_flow`. Every field left out simply leaves its `StructuringResult` field `None` rather than estimated. A bad pro forma input (negative assets, non-positive invested capital, non-positive payback cash flow) raises the same `ValueError` → `"error"` trace path already used for bad `SynergyAssumptions`/the base `StructuringAssumptions`.

**Risk** now splits the same way: `app/services/finance/risk_scoring.py`'s `compute_risk_score()` takes a list of caller-named risks — each with a stated probability (0–1) and a stated dollar impact if realised, plus the deal's consideration value — and computes `expected_loss = probability × impact_amount` and `exposure_pct = expected_loss / deal_value` per risk, bucketing each (and the portfolio total) into a severity band (`low`/`medium`/`high`/`critical`) against fixed exposure-pct thresholds (1%/5%/10%) so the bands scale sensibly across deals of very different size. Tested against a hand-calculated reference plus a full matrix of invalid-input rejections (`tests/test_finance_risk_scoring.py`). `risk_node` only computes a score when the caller supplies `RiskAssumptions` (`deal_value` + a list of `RiskItem`s) — without it, there is simply no score in the response (same "nothing to guess with" discipline as Synergy/Structuring), and the node still runs its narrative brief either way. When a score is computed, it's tagged `CALCULATED` (pure arithmetic over caller-supplied figures) and fed into the risk brief's prompt as a fact the LLM must restate exactly, never recompute; a bad risk assumption (probability outside `[0,1]`, negative impact, non-positive deal value) is caught as a `ValueError` and recorded as the node's `"error"`, same pattern as Synergy/Structuring's assumption validation.

### 5f. Phase 6: Devil's Advocate and Investment Committee — critique before recommendation, and only ever over what actually ran

`devils_advocate_node` runs right before `investment_committee_node` in the graph's fixed order (§5c's diagram), and is handed exactly what the earlier agents produced — never the Investment Committee's output, which doesn't exist yet at this point in the linear graph, so there is no possibility of the critique seeing (and rubber-stamping) the recommendation it's meant to stress-test. Its system prompt explicitly instructs it not to soften its critique to be agreeable, and to name what's missing rather than critique thin air if little has actually run. If nothing upstream produced any notes at all, it records `"not_implemented"` rather than inventing a critique with nothing to react to.

`investment_committee_node` synthesizes a recommendation from whatever combination of Research/Financial-Analyst/Valuation/Synergy/Risk/Structuring/Devil's-Advocate output is actually present, and its prompt explicitly lists which agents' output it had and which it didn't (`"Missing (not run this time): Synergy, Structuring."`) — the system prompt forbids implying a fuller analysis happened than what it was actually given. Like Devil's Advocate, if literally nothing is available, it records `"not_implemented"`.

Every successful run also sets `requires_human_review: true` on the response. This is non-negotiable per this section's own discipline: an `AI_GENERATED` recommendation — however much real, `CALCULATED`/`ESTIMATED` data it was built on — is never treated as a final decision. The flag is not a UI suggestion the frontend can choose to show; it is set unconditionally by the node itself whenever a recommendation exists, so there is no code path that produces a recommendation without it.

Verification: `tests/test_agent_graph.py` covers every new node's success path (with a mocked `LLMClient`, consistent with §5b/§5c's "LLM boundary is one mockable seam" approach), its "not enough to run on" path, and — for Synergy/Structuring — both a bad-assumptions `ValueError` path and the case where the deterministic number is computed successfully but the narrative LLM call then fails (the real number is kept; only the trace is marked `"error"`). `tests/test_api.py` exercises `POST /api/v1/agents/run` end-to-end with both assumption objects supplied over real HTTP. Verified live against local Postgres: with a real `GEMINI_API_KEY` configured but every narrative call blocked by this sandbox's egress policy (§5b), the synergy and structuring numbers still came back fully correct (e.g. `present_value: 115.289...`, `accretion_dilution_pct: 0.082`) while every LLM-dependent node's trace entry honestly reported the same sandbox-network error — confirming the deterministic layer is fully decoupled from, and unaffected by, whether the LLM is reachable.

### 5g. Synergy / Risk / Structuring / Investment Committee frontend workspaces

Four small pages, each calling the one `POST /api/v1/agents/run` endpoint with whichever inputs that page is responsible for, and each rendering a shared `<AgentTrace>` component (`frontend/src/components/AgentTrace.tsx`) that lists every one of the 10 agents' status (ran / failed / not run) with its detail message — so a page never hides a partial or failed run behind a generic spinner-then-blank-state.

- **`/synergies`**: an editable-assumptions form (run-rates, revenue margin, ramp schedule, tax and discount rate, optional per-year integration costs) feeding `synergy_assumptions`; on success, renders the real year-by-year PV table (including the integration-cost and net-after-tax columns whenever any integration cost is non-zero) and the LLM's narrative, both tagged with the `ESTIMATED` provenance badge.
- **`/structuring`**: the equivalent editable form for `structuring_assumptions` (net income, share counts, consideration mix, financing rate, optional synergies) plus an optional pro forma section (book assets/liabilities, new debt/equity, EBIT + invested capital, incremental cash flow); renders standalone vs. pro forma EPS and the accretion/dilution percentage, plus the goodwill/balance-sheet, ROIC and payback cards whenever their own inputs were supplied, all tagged `CALCULATED` or `ESTIMATED` to match what the backend actually computed.
- **`/risk`**: an editable list of named risks (category, probability, impact, optional mitigation) plus a deal-value field feeding `risk_assumptions`; on success, renders the `CALCULATED`-tagged expected-loss table (per-risk and total, with severity badges) above the `AI_GENERATED`-tagged brief. An empty risk list still runs the narrative-only brief, same as before this phase.
- **`/committee`**: runs the full pipeline and, whenever the response carries `requires_human_review: true`, shows a non-dismissible amber banner above the recommendation naming it as AI-generated prose that must not be acted on without a human reviewer's sign-off, with a "Mark as reviewed by a human" acknowledgement the analyst can click (purely a local UI state — it does not call back to the API or change the stored flag, since this is a human checkpoint in the workflow, not a permission system). Below that, the recommendation (if one was reached) is laid out above every contributing agent's notes (Research, Synergy, Risk, Structuring, Devil's Advocate), each with its own provenance badge; if the committee had nothing to synthesize, the page says so rather than showing an empty recommendation box.

None of these pages invents a number client-side — every figure shown is exactly what the backend returned, and a failed or skipped agent is shown as such via `AgentTrace` rather than silently omitted. Verified by running both servers against local Postgres and loading all four routes (`200` on each); the same sandbox-blocked-Gemini behavior documented in §5b/§5f means the narrative text these pages display will be empty/erroring in this environment specifically, while the deterministic Synergy/Structuring numbers render correctly regardless.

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
