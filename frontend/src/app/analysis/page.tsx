"use client";

import { useState } from "react";
import { BarChart3, TrendingUp } from "lucide-react";
import type {
  AnomalyFlag,
  CalculatedMetric,
  Company,
  DealSummary,
  DealView,
  FinancialAnalysisAssumptions,
  ForecastResult,
} from "@/lib/api";
import { runAgents } from "@/lib/api";
import { fmtDate } from "@/lib/format";
import { usePreferences } from "@/lib/preferences";
import { useApi } from "@/lib/useApi";
import { AgentTrace } from "@/components/AgentTrace";
import { ProvenanceBadge } from "@/components/ProvenanceBadge";
import { Empty, ErrorState, Loading } from "@/components/States";

// Ratio categories the Phase 3 engine (app/services/finance/ratios.py) computes,
// and what each currently needs that isn't yet loaded as real observations for
// either party to the case-study deal. Kept here (not just in backend docs) so
// an analyst sees the gap right where they'd look for the ratio. TCPL's current
// ratio/quick ratio/cash ratio, debt-to-equity/debt-to-assets/net-debt-to-EBITDA
// and asset turnover/receivable days are now loaded (REPORTED, cross-validated
// secondary balance-sheet figures) and show up above — see docs/ARCHITECTURE.md.
const BLOCKED_CATEGORIES: { category: string; needs: string; metrics: string }[] = [
  {
    category: "Leverage (interest-based)",
    needs: "interest expense (not carried by the aggregators used for TCPL's balance sheet)",
    metrics: "interest coverage",
  },
  {
    category: "Efficiency (COGS-based)",
    needs: "cost of goods sold, trade payables matched to it",
    metrics: "inventory days, payable days, cash conversion cycle",
  },
  {
    category: "Return-based profitability",
    needs: "net profit (PAT) for TCPL — not yet sourced",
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

function SeverityDot({ severity }: { severity: "moderate" | "severe" }) {
  const cls = severity === "severe" ? "bg-[var(--danger,#dc2626)] text-white" : "bg-amber-500/90 text-white";
  return <span className={`rounded px-2 py-0.5 text-[11px] font-medium ${cls}`}>{severity}</span>;
}

function AnomalyTable({ flags }: { flags: AnomalyFlag[] }) {
  const { prefs } = usePreferences();
  const fmt = (n: number) => n.toLocaleString(prefs.numberStyle === "indian" ? "en-IN" : "en-US", { maximumFractionDigits: 4 });
  if (flags.length === 0) {
    return <p className="rounded-md border border-rule bg-panel-sunk p-3 text-[13px] text-ink-3">No anomalies flagged against the stated thresholds/bands.</p>;
  }
  return (
    <div className="overflow-x-auto rounded-md border border-rule">
      <table className="w-full text-sm">
        <thead className="bg-panel-sunk text-ink-3">
          <tr>
            <th className="px-3 py-2 text-left">Metric</th>
            <th className="px-3 py-2 text-left">Kind</th>
            <th className="px-3 py-2 text-left">Period</th>
            <th className="num px-3 py-2 text-right">Value</th>
            <th className="num px-3 py-2 text-right">Reference</th>
            <th className="num px-3 py-2 text-right">Deviation</th>
            <th className="px-3 py-2 text-left">Severity</th>
          </tr>
        </thead>
        <tbody>
          {flags.map((f, i) => (
            <tr key={i} className="border-t border-rule">
              <td className="px-3 py-2 text-ink">{f.metric}</td>
              <td className="px-3 py-2 text-ink-3">{f.kind === "yoy_growth" ? "YoY growth" : "Ratio threshold"}</td>
              <td className="px-3 py-2 text-ink-3">{f.period_label}</td>
              <td className="num px-3 py-2 text-right">{fmt(f.value)}</td>
              <td className="num px-3 py-2 text-right">{f.reference_value === null ? "—" : fmt(f.reference_value)}</td>
              <td className="num px-3 py-2 text-right">{fmt(f.deviation)}</td>
              <td className="px-3 py-2">
                <SeverityDot severity={f.severity} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function ForecastCard({ result }: { result: ForecastResult }) {
  const { prefs } = usePreferences();
  const fmt = (n: number) => n.toLocaleString(prefs.numberStyle === "indian" ? "en-IN" : "en-US", { maximumFractionDigits: 2 });
  return (
    <div className="rounded-md border border-rule bg-panel p-4">
      <div className="flex items-baseline justify-between gap-2">
        <p className="text-[13px] text-ink-3">Linear-trend forecast — {result.metric}</p>
        <ProvenanceBadge value="ESTIMATED" />
      </div>
      <p className="num mt-1 text-[22px] font-semibold text-ink">{result.forecasted_values.map(fmt).join(", ")}</p>
      <p className="mt-2 text-[12px] text-ink-3">
        slope {fmt(result.slope)}, intercept {fmt(result.intercept)}, R&sup2; {fmt(result.r_squared)} — a straight-line
        extrapolation of the series given, not a market prediction.
      </p>
    </div>
  );
}

function AnomalyForecastTool({ dealId }: { dealId: string }) {
  const [periods, setPeriods] = useState("FY22, FY23, FY24");
  const [values, setValues] = useState("100, 112, 168");
  const [threshold, setThreshold] = useState(0.3);
  const [forecastValues, setForecastValues] = useState("100, 112, 126, 141");
  const [periodsAhead, setPeriodsAhead] = useState(2);
  const [runForecast, setRunForecast] = useState(true);
  const [result, setResult] = useState<Awaited<ReturnType<typeof runAgents>> | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function parseList(s: string): number[] {
    return s
      .split(",")
      .map((x) => x.trim())
      .filter((x) => x.length > 0)
      .map(Number)
      .filter((x) => !Number.isNaN(x));
  }

  async function run() {
    setLoading(true);
    setError(null);
    try {
      const periodLabels = periods
        .split(",")
        .map((x) => x.trim())
        .filter((x) => x.length > 0);
      const seriesValues = parseList(values);
      const financial_analysis_assumptions: FinancialAnalysisAssumptions = {};
      if (periodLabels.length >= 2 && seriesValues.length === periodLabels.length) {
        financial_analysis_assumptions.yoy_series = [{ metric: "revenue", periods: periodLabels, values: seriesValues }];
        financial_analysis_assumptions.yoy_threshold = threshold;
      }
      if (runForecast) {
        const fv = parseList(forecastValues);
        if (fv.length >= 2) {
          financial_analysis_assumptions.forecast_metric = "revenue";
          financial_analysis_assumptions.forecast_values = fv;
          financial_analysis_assumptions.forecast_periods_ahead = periodsAhead;
        }
      }
      const r = await runAgents({ deal_id: dealId, financial_analysis_assumptions });
      setResult(r);
    } catch (e) {
      setError((e as Error).message);
      setResult(null);
    } finally {
      setLoading(false);
    }
  }

  return (
    <section className="space-y-3 rounded-md border border-rule bg-panel p-4">
      <div className="flex items-center gap-2">
        <TrendingUp className="h-4 w-4 text-ink-2" aria-hidden />
        <h2 className="text-[15px] font-semibold text-ink-2">Anomaly detection &amp; trend forecast</h2>
      </div>
      <p className="text-[13px] text-ink-3">
        Give a metric&apos;s own period-by-period history and DEALIQ flags any year-on-year swing past the threshold
        below (deterministic arithmetic, CALCULATED), and/or fits a straight line through a stated series to project
        it forward (ESTIMATED — a projection, never an observed fact). Nothing here is invented: an empty or
        single-point series simply produces no flag and no forecast.
      </p>

      <div className="grid gap-3 sm:grid-cols-2">
        <label className="block text-sm">
          <span className="text-ink-2">Period labels (comma-separated, oldest first)</span>
          <input
            value={periods}
            onChange={(e) => setPeriods(e.target.value)}
            className="mt-1 w-full rounded border border-rule-strong bg-panel-sunk px-2.5 py-1.5 outline-none focus-visible:ring-2 focus-visible:ring-accent"
          />
        </label>
        <label className="block text-sm">
          <span className="text-ink-2">Values (same count, same order)</span>
          <input
            value={values}
            onChange={(e) => setValues(e.target.value)}
            className="num mt-1 w-full rounded border border-rule-strong bg-panel-sunk px-2.5 py-1.5 outline-none focus-visible:ring-2 focus-visible:ring-accent"
          />
        </label>
        <label className="block text-sm">
          <span className="text-ink-2">YoY anomaly threshold (decimal, e.g. 0.3 = 30%)</span>
          <input
            type="number"
            step={0.05}
            value={threshold}
            onChange={(e) => setThreshold(Number(e.target.value))}
            className="num mt-1 w-full rounded border border-rule-strong bg-panel-sunk px-2.5 py-1.5 outline-none focus-visible:ring-2 focus-visible:ring-accent"
          />
        </label>
        <label className="flex items-center gap-2 self-end pb-1.5 text-sm">
          <input type="checkbox" checked={runForecast} onChange={(e) => setRunForecast(e.target.checked)} />
          <span className="text-ink-2">Also forecast a series</span>
        </label>
        {runForecast && (
          <>
            <label className="block text-sm">
              <span className="text-ink-2">Series to forecast (comma-separated)</span>
              <input
                value={forecastValues}
                onChange={(e) => setForecastValues(e.target.value)}
                className="num mt-1 w-full rounded border border-rule-strong bg-panel-sunk px-2.5 py-1.5 outline-none focus-visible:ring-2 focus-visible:ring-accent"
              />
            </label>
            <label className="block text-sm">
              <span className="text-ink-2">Periods ahead to project</span>
              <input
                type="number"
                min={1}
                step={1}
                value={periodsAhead}
                onChange={(e) => setPeriodsAhead(Number(e.target.value))}
                className="num mt-1 w-full rounded border border-rule-strong bg-panel-sunk px-2.5 py-1.5 outline-none focus-visible:ring-2 focus-visible:ring-accent"
              />
            </label>
          </>
        )}
      </div>

      <div>
        <button
          type="button"
          onClick={run}
          disabled={loading}
          className="rounded bg-accent px-4 py-2 text-sm font-medium text-accent-ink disabled:opacity-50"
        >
          {loading ? "Analyzing…" : "Detect anomalies & forecast"}
        </button>
      </div>

      {error && <ErrorState message={error} onRetry={run} />}

      {!loading && result?.anomaly_flags && (
        <div className="space-y-2">
          <div className="flex items-center gap-2">
            <h3 className="text-[14px] font-semibold text-ink-2">Anomaly flags</h3>
            {result.anomaly_flags_provenance && <ProvenanceBadge value={result.anomaly_flags_provenance} />}
          </div>
          <AnomalyTable flags={result.anomaly_flags} />
        </div>
      )}

      {!loading && result?.forecast_result && <ForecastCard result={result.forecast_result} />}

      {!loading && result?.financial_analyst_notes && (
        <div className="space-y-2">
          <div className="flex items-center gap-2">
            <h3 className="text-[14px] font-semibold text-ink-2">Analyst brief</h3>
            {result.financial_analyst_provenance && <ProvenanceBadge value={result.financial_analyst_provenance} />}
          </div>
          <p className="rounded-md border border-rule bg-panel-sunk p-3 text-sm text-ink">{result.financial_analyst_notes}</p>
          <AgentTrace trace={result.agent_trace} />
        </div>
      )}
    </section>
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
          from stored, sourced observations — never fabricated, never estimated by an LLM. Below that, a
          deterministic anomaly-detection and trend-forecasting tool over any series you give it.
        </p>
      </header>

      {(deals.status === "loading" || (dealId && view.status === "loading")) && <Loading label="Loading financial analysis" />}
      {deals.status === "error" && <ErrorState message={deals.error} onRetry={deals.retry} />}
      {view.status === "error" && <ErrorState message={view.error} onRetry={view.retry} />}
      {!dealId && deals.status === "ready" && <Empty title="No case-study deal loaded yet" />}
      {view.status === "ready" && <AnalysisView view={view.data} />}
      {dealId && <AnomalyForecastTool dealId={dealId} />}
    </div>
  );
}
