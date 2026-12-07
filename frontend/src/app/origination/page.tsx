"use client";

import { useState } from "react";
import { ExternalLink, Search, X } from "lucide-react";
import type { OriginationUniverse, ScreeningCandidate, ScreeningResult, Source } from "@/lib/api";
import { fmtObservation, TIER_LABEL } from "@/lib/format";
import { usePreferences } from "@/lib/preferences";
import { useApi } from "@/lib/useApi";
import { screenMandate } from "@/lib/api";
import { ProvenanceBadge } from "@/components/ProvenanceBadge";
import { Empty, ErrorState, Loading } from "@/components/States";

const EXAMPLES = [
  "Indian packaged snacks companies with revenue between 1000 crore and 2000 crore and positive EBITDA margin",
  "FMCG bakery targets with EBITDA margin above 12%",
  "Cremica or English Oven bakery acquisition",
];

function SourceChip({ source }: { source: Source }) {
  return (
    <a
      href={source.url}
      target="_blank"
      rel="noopener noreferrer"
      className="inline-flex items-center gap-1 rounded border border-rule px-1.5 py-0.5 text-[12px] text-ink-2 hover:text-ink hover:border-rule-strong"
      title={`${source.title} — ${source.publisher}`}
    >
      {TIER_LABEL[source.tier]}
      <ExternalLink className="h-3 w-3" aria-hidden />
    </a>
  );
}

function FitScoreBadge({ score, breakdown }: { score: number; breakdown: Record<string, number> | null }) {
  const title = breakdown
    ? Object.entries(breakdown)
        .map(([name, s]) => `${name}: ${Math.round(s * 100)}%`)
        .join(" · ")
    : undefined;
  const tone = score >= 75 ? "text-ok" : score >= 40 ? "text-amber-600 dark:text-amber-400" : "text-ink-3";
  return (
    <span title={title} className={`num rounded border border-rule px-1.5 py-0.5 text-[12px] font-medium ${tone}`}>
      Fit {Math.round(score)}
    </span>
  );
}

function CandidateCard({ candidate }: { candidate: ScreeningCandidate }) {
  const { prefs } = usePreferences();
  const { company, reasons, observations, sources, matched, fit_score, fit_score_breakdown } = candidate;
  return (
    <div className={`rounded-md border p-4 ${matched ? "border-rule-strong bg-panel" : "border-rule bg-panel-sunk opacity-80"}`}>
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <div>
          <p className="font-semibold text-ink">{company.short_name}</p>
          <p className="text-[13px] text-ink-3">
            {company.legal_name}
            {company.nse_symbol && ` · NSE: ${company.nse_symbol}`}
            {company.bse_code && ` · BSE: ${company.bse_code}`}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <p className="text-[13px] text-ink-3">{company.sector}</p>
          {fit_score != null && <FitScoreBadge score={fit_score} breakdown={fit_score_breakdown} />}
        </div>
      </div>

      {observations.length > 0 && (
        <dl className="mt-3 flex flex-wrap gap-x-6 gap-y-1 text-sm">
          {observations.map((o) => (
            <div key={o.id}>
              <dt className="text-ink-3">{o.label}</dt>
              <dd className="num font-medium">
                {fmtObservation(o, prefs.numberStyle)} <ProvenanceBadge value={o.provenance} />
              </dd>
            </div>
          ))}
        </dl>
      )}

      <ul className="mt-3 space-y-1 text-[13px] text-ink-2">
        {reasons.map((r, i) => (
          <li key={i} className="flex gap-1.5">
            <span className={matched ? "text-ok" : "text-ink-3"}>{matched ? "✓" : "–"}</span>
            {r}
          </li>
        ))}
      </ul>

      {sources.length > 0 && (
        <div className="mt-3 flex flex-wrap gap-1.5">
          {sources.map((s) => <SourceChip key={s.id} source={s} />)}
        </div>
      )}
    </div>
  );
}

function ResultsView({ result }: { result: ScreeningResult }) {
  const { criteria, matched, excluded, universe_size, universe_notes } = result;
  const filters: string[] = [];
  if (criteria.revenue_min_crore != null || criteria.revenue_max_crore != null) {
    filters.push(
      `Revenue ${criteria.revenue_min_crore != null ? `≥ ₹${criteria.revenue_min_crore.toLocaleString("en-IN")} cr` : ""}${
        criteria.revenue_min_crore != null && criteria.revenue_max_crore != null ? ", " : ""
      }${criteria.revenue_max_crore != null ? `≤ ₹${criteria.revenue_max_crore.toLocaleString("en-IN")} cr` : ""}`
    );
  }
  if (criteria.ebitda_margin_min_percent != null) filters.push(`EBITDA margin ≥ ${criteria.ebitda_margin_min_percent}%`);
  if (criteria.require_positive_profitability) filters.push("Positive profitability");
  if (criteria.sector_keywords.length) filters.push(`Sector/brand terms: ${criteria.sector_keywords.join(", ")}`);
  if (criteria.geography_keywords.length) filters.push(`Geography: ${criteria.geography_keywords.join(", ")}`);

  return (
    <div className="space-y-6">
      <div className="rounded-md border border-rule bg-panel-sunk p-4">
        <p className="text-[13px] text-ink-3">Understood from the mandate</p>
        {filters.length === 0 ? (
          <p className="mt-1 text-sm text-ink-2">No specific filters recognised — showing the full universe.</p>
        ) : (
          <ul className="mt-1 flex flex-wrap gap-x-4 gap-y-1 text-sm">
            {filters.map((f, i) => <li key={i} className="text-ink">{f}</li>)}
          </ul>
        )}
        <p className="mt-2 text-[13px] text-ink-3">
          Screened {universe_size} {universe_size === 1 ? "company" : "companies"} — matched {matched.length}, excluded {excluded.length}.
        </p>
      </div>

      {matched.length > 0 && (
        <section>
          <h2 className="text-[15px] font-semibold text-ink-2">Matched ({matched.length})</h2>
          <div className="mt-2 space-y-3">
            {matched.map((c) => <CandidateCard key={c.company.id} candidate={c} />)}
          </div>
        </section>
      )}

      {excluded.length > 0 && (
        <section>
          <h2 className="text-[15px] font-semibold text-ink-2">Excluded ({excluded.length})</h2>
          <div className="mt-2 space-y-3">
            {excluded.map((c) => <CandidateCard key={c.company.id} candidate={c} />)}
          </div>
        </section>
      )}

      {matched.length === 0 && excluded.length === 0 && <Empty title="No companies in the universe to screen." />}

      {universe_notes.length > 0 && (
        <details className="rounded-md border border-dashed border-rule-strong p-3 text-[13px] text-ink-3">
          <summary className="cursor-pointer select-none font-medium text-ink-2">About this screening universe</summary>
          <ul className="mt-2 list-disc space-y-1 pl-4">
            {universe_notes.map((n, i) => <li key={i}>{n}</li>)}
          </ul>
        </details>
      )}
    </div>
  );
}

export default function OriginationPage() {
  const [mandate, setMandate] = useState("");
  const [submitted, setSubmitted] = useState<string | null>(null);
  const [result, setResult] = useState<ScreeningResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const universe = useApi<OriginationUniverse>("/api/v1/origination/universe");

  async function runScreen(text: string) {
    const trimmed = text.trim();
    if (!trimmed) return;
    setSubmitted(trimmed);
    setLoading(true);
    setError(null);
    try {
      const r = await screenMandate(trimmed);
      setResult(r);
    } catch (e) {
      setError((e as Error).message);
      setResult(null);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="max-w-3xl space-y-6">
      <header>
        <p className="flex items-center gap-2 text-sm text-ink-2">
          <Search className="h-4 w-4" aria-hidden /> Module 1 of 8
        </p>
        <h1 className="mt-1 text-[34px] font-semibold">Deal Origination</h1>
        <p className="mt-2 max-w-[68ch] text-ink-2">
          Describe an acquisition mandate in plain language. DEALIQ parses the revenue band, profitability
          requirement and sector terms deterministically, screens them against a sourced universe, and ranks
          every candidate — matched or excluded — by a weighted strategic-fit score across the mandate&apos;s
          actual criteria, not just a keyword pass/fail. No figure is shown without the filing it came from.
        </p>
      </header>

      <div className="rounded-md border border-rule bg-panel p-4">
        <label htmlFor="mandate" className="text-sm font-medium text-ink-2">Mandate</label>
        <div className="mt-1.5 flex gap-2">
          <input
            id="mandate"
            value={mandate}
            onChange={(e) => setMandate(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && runScreen(mandate)}
            placeholder="e.g. Indian packaged snacks companies with revenue between 1000 and 2000 crore"
            className="flex-1 rounded border border-rule-strong bg-panel-sunk px-3 py-2 text-sm outline-none focus-visible:ring-2 focus-visible:ring-accent"
          />
          {mandate && (
            <button
              type="button"
              onClick={() => setMandate("")}
              aria-label="Clear mandate"
              className="rounded border border-rule-strong px-2 text-ink-3 hover:text-ink"
            >
              <X className="h-4 w-4" aria-hidden />
            </button>
          )}
          <button
            type="button"
            onClick={() => runScreen(mandate)}
            disabled={!mandate.trim() || loading}
            className="rounded bg-accent px-4 py-2 text-sm font-medium text-accent-ink disabled:opacity-50"
          >
            Screen
          </button>
        </div>
        <div className="mt-2.5 flex flex-wrap gap-1.5">
          {EXAMPLES.map((ex) => (
            <button
              key={ex}
              type="button"
              onClick={() => {
                setMandate(ex);
                runScreen(ex);
              }}
              className="rounded-full border border-rule px-2.5 py-1 text-[12px] text-ink-2 hover:border-rule-strong hover:text-ink"
            >
              {ex}
            </button>
          ))}
        </div>
        {universe.status === "ready" && (
          <p className="mt-3 text-[13px] text-ink-3">
            Screens {universe.data.companies.length} companies today ({universe.data.companies.map((c) => c.short_name).join(", ")}).
            This grows as Phase 2 ingestion adds more.
          </p>
        )}
      </div>

      {loading && <Loading label="Screening" />}
      {error && <ErrorState message={error} onRetry={() => runScreen(submitted ?? mandate)} />}
      {!loading && !error && result && <ResultsView result={result} />}
      {!loading && !error && !result && (
        <Empty title="No mandate screened yet">Type a mandate above, or pick one of the examples, to see sourced results.</Empty>
      )}
    </div>
  );
}
