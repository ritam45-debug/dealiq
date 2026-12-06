# CLAUDE.md — DEALIQ project conventions

Read this before changing anything. Architecture: `docs/ARCHITECTURE.md`.

## Non-negotiables

1. **No invented numbers.** Every financial figure is either a stored observation with a source, or computed by a deterministic function in `backend/app/services/finance/`. Never hardcode a figure in the frontend, a prompt, or a fixture without a source entry. Empty state beats a plausible guess.
2. **LLMs explain; code calculates.** Agents get numbers by calling engine tools. Agent output is tagged `AI_GENERATED`.
3. **Provenance on everything.** Classes: `VERIFIED` (tier 1–2 source only), `REPORTED` (tier 3–4), `CALCULATED`, `ESTIMATED`, `AI_GENERATED`. Displayed values use `<ProvenanceBadge>`.
4. **Point-in-time.** Anything about a deal must respect `as_of`. Filter on both the observation's and the source's `published_on`. Add a test for any new field that carries a date.
5. **Entity separation.** Target (e.g. Capital Foods) and acquirer consolidated figures stay in separate rows with an explicit `basis`. Never sum or blend them without a calculation record.
6. **Secrets server-side only.** Only `NEXT_PUBLIC_API_BASE_URL` may reach the browser. Never commit `.env` files or uploaded documents.

## Adding seed data

Edit or add a JSON file in `backend/app/data/`. Every observation needs `source_id`, `published_on`, `basis`, `provenance`, and `source_page` where available. `SeedStore` refuses to load data that breaks the rules; run `pytest` after edits.

## Backend conventions

- Python 3.12+, FastAPI, Pydantic v2. Routes in `app/api/`, logic in `app/services/`, data access in `app/repositories/`.
- Finance functions are pure, typed, and raise `ValueError` for meaningless inputs (negative revenue, zero base) instead of returning a number.
- Every finance function gets a test against an independently calculated reference value.
- The module registry `app/services/modules.py` is the single source of truth for module status. Update it when a capability ships.
- Pin new dependencies in `requirements.txt` when introduced.

## Frontend conventions

- Next.js App Router, TypeScript strict, Tailwind 4 with tokens in `src/app/globals.css`. Use token classes (`bg-panel`, `text-ink-2`, `border-rule`), not raw colours.
- Numbers: `.num` class (tabular figures) and the helpers in `src/lib/format.ts`, which always show unit and currency.
- Data fetching through `useApi`; every view handles loading, error (with retry) and empty states.
- Types in `src/lib/api.ts` mirror the Pydantic models. Change both together.
- No decorative controls: every button does what it says.

## Workflow

- One phase per branch (`phase-N-<name>`), small commits.
- Before calling a phase done: `pytest -q`, `npm run typecheck && npm run lint && npm run build`, run both servers and check the UI.
- Report at the end of each phase: what was built, files changed, dependencies added, tests and results, open issues, how to run.
