"use client";

import { BarChart3 } from "lucide-react";
import type { CalculatedMetric, Company, DealSummary, DealView } from "@/lib/api";
import { fmtDate } from "@/lib/format";
import { usePreferences } from "@/lib/preferences";
import { useApi } from "@/lib/useApi";
import { ProvenanceBadge } from "@/components/ProvenanceBadge";
import { Empty, ErrorState, Loading } from "@/components/States";

// Ratio categories the Phase 3 engine (app/services/finance/ratios.py) computes,
// and what each currently needs that isn't yet loaded as real observations for
// either party to the case-study deal. Kept here (not just in backend docs) so
// an analyst sees the gap right where they'd look for the ratio.
const BLOCKED_CATEGORIES: { category: string; needs: string; metrics: string }[] = [
  {
    category: "Liquidity",
    needs: "current assets, current liabilities, inventories, cash and equivalents",
    metrics: "current ratio, quick ratio, cash ratio",
  },
  {
    category: "Leverage",
    needs: "total debt, shareholders' equity, interest expense",
    metrics: "debt-to-equity, debt-to-assets, interest coverage, net debt / EBITDA",
  },
  {
    category: "Efficiency",
    needs: "inventories, trade receivables/payables, cost of goods sold, total assets",
    metrics: "asset turnover, inventory days, receivable days, payable days, cash conversion cycle",
  },
  {
    category: "Return-based profitability",
    needs: "shareholders' equity, total assets",
    metrics: "ROE, ROA, ROCE",
  },
];

function todayIso(): string {
  return new Date().toISOString().slice(0, 10);
}

function MetricCard({ metric }: { metric: CalculatedMetric }) {
  const { prefs } = usePreferences();
  const display =
    metric.unit === "percent"
      ? `${metric.value.toLocaleString(prefs.numberStyle === "indian" ? "en-IN" : "en-US", { maximumFractionDigits: 2 })}%`
      : metric.unit === "x"
        ? `${metric.value.toLocaleString(prefs.numberStyle === "indian" ? "en-IN" : "en-US", { maximumFractionDigits: 2 })}x`
        : metric.value.toLocaleString(prefs.numberStyle === "indian" ? "en-IN" : "en-US", { maximumFractionDigits: 2 });
  return (
    <div className="rounded-md border border-rule bg-panel p-4">
      <div className="flex items-baseline justify-between gap-2">
        <p className="text-[13px] text-ink-3">{metric.label}</p>
        <ProvenanceBadge value="CALCULATED" />
      </div>
      <p className="num mt-1 text-[26px] font-semibold text-ink">{display}</p>
      <p className="mt-2 text-[12px] text-ink-3">{metric.formula}</p>
    </div>
  );
}

function CompanyRatioSection({ company, metrics }: { company: Company; metrics: CalculatedMetric[] }) {
  if (metrics.length === 0) return null;
  return (
    <section>
      <h2 className="text-[15px] font-semibold text-ink-2">
        {company.short_name} <span className="font-normal text-ink-3">· {company.legal_name}</span>
      </h2>
      <div className="mt-2 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {metrics.map((m, i) => (
          <MetricCard key={`${m.metric}-${i}`} metric={m} />
        ))}
      </div>
    </section>
  );
}

function AnalysisView({ view }: { view: DealView }) {
  const byCompany = (companyId: string) =>
    view.calculated.filter((m) => view.observations.some((o) => m.inputs.includes(o.id) && o.company_id === companyId));

  const acquirerMetrics = byCompany(view.acquirer.id);
  const targetMetrics = byCompany(view.target.id);
  const hasAny = acquirerMetrics.length > 0 || targetMetrics.length > 0;

  return (
    <div className="space-y-6">
      <div className="rounded-md border border-rule bg-panel-sunk p-4 text-[13px] text-ink-2">
        Ratios below are computed live from the observations stored for{" "}
        <span className="font-medium text-ink">{view.deal.name}</span>, as of {fmtDate(view.as_of)}. Every number carries
        the exact observation IDs it was computed from — nothing here is estimated or assumed.
      </div>

      {!hasAny && <Empty title="No ratios computable yet">Neither party has a matching metric pair (e.g. revenue + EBITDA for the same period) loaded yet.</Empty>}
      <CompanyRatioSection company={view.acquirer} metrics={acquirerMetrics} />
      <CompanyRatioSection company={view.target} metrics={targetMetrics} />

      <section className="rounded-md border border-dashed border-rule-strong p-4">
        <h2 className="text-[15px] font-semibold text-ink-2">Not yet computable from real data</h2>
        <p className="mt-1 text-[13px] text-ink-3">
          The ratio engine (deterministic, hand-verified) supports these categories, but neither party currently has
          the required balance-sheet line items loaded as sourced observations:
        </p>
        <ul className="mt-3 space-y-2 text-[13px]">
          {BLOCKED_CATEGORIES.map((b) => (
            <li key={b.category} className="rounded border border-rule bg-panel-sunk p-2.5">
              <span className="font-medium text-ink">{b.category}</span>
              <span className="text-ink-3"> — {b.metrics}</span>
              <br />
              <span className="text-ink-3">Needs: {b.needs}</span>
            </li>
          ))}
        </ul>
      </section>

      {view.limitations.length > 0 && (
        <details className="rounded-md border border-dashed border-rule-strong p-3 text-[13px] text-ink-3">
          <summary className="cursor-pointer select-none font-medium text-ink-2">Known data limitations for this deal</summary>
          <ul className="mt-2 list-disc space-y-1 pl-4">
            {view.limitations.map((l, i) => <li key={i}>{l}</li>)}
          </ul>
        </details>
      )}
    </div>
  );
}

export default function AnalysisPage() {
  const deals = useApi<DealSummary[]>("/api/v1/deals");
  const dealId = deals.status === "ready" ? deals.data[0]?.id : null;
  const view = useApi<DealView>(dealId ? `/api/v1/deals/${dealId}?as_of=${todayIso()}` : null);

  return (
    <div className="max-w-3xl space-y-6">
      <header>
        <p className="flex items-center gap-2 text-sm text-ink-2">
          <BarChart3 className="h-4 w-4" aria-hidden /> Module 3 of 8
        </p>
        <h1 className="mt-1 text-[34px] font-semibold">Financial Analysis</h1>
        <p className="mt-2 max-w-[68ch] text-ink-2">
          Profitability, growth, liquidity, leverage and efficiency ratios, computed by a pure deterministic engine
          from stored, sourced observations — never fabricated, never estimated by an LLM.
        </p>
      </header>

      {(deals.status === "loading" || (dealId && view.status === "loading")) && <Loading label="Loading financial analysis" />}
      {deals.status === "error" && <ErrorState message={deals.error} onRetry={deals.retry} />}
      {view.status === "error" && <ErrorState message={view.error} onRetry={view.retry} />}
      {!dealId && deals.status === "ready" && <Empty title="No case-study deal loaded yet" />}
      {view.status === "ready" && <AnalysisView view={view.data} />}
    </div>
  );
}
