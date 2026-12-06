"use client";

import { Scale } from "lucide-react";
import type { CalculatedMetric, DealSummary, DealView } from "@/lib/api";
import { fmtDate } from "@/lib/format";
import { usePreferences } from "@/lib/preferences";
import { useApi } from "@/lib/useApi";
import { ProvenanceBadge } from "@/components/ProvenanceBadge";
import { Empty, ErrorState, Loading } from "@/components/States";

const METHODS: { name: string; engine: string; status: "real-data" | "built-not-wired"; note: string }[] = [
  {
    name: "Precedent Transactions",
    engine: "app/services/finance/comps.py — precedent_transactions_range()",
    status: "real-data",
    note: "The Capital Foods deal itself is the only completed precedent transaction loaded (EV ₹5,100 cr / FY2022-23 revenue ₹705.5 cr = 7.23x). One data point is not enough to build a defensible median multiple — a precedent set needs several comparable deals, which is a Phase-4-or-later ingestion task.",
  },
  {
    name: "Comparable Companies (CCA)",
    engine: "app/services/finance/comps.py — cca_range()",
    status: "built-not-wired",
    note: "Prataap Snacks and Mrs Bector's have real FY2024 revenue/EBITDA/net profit loaded, but no market enterprise value or market capitalisation is loaded for either — so EV/EBITDA and P/E trading multiples cannot be derived without fabricating a quote. Needs a same-day NSE/BSE closing-price ingestion.",
  },
  {
    name: "DCF (FCFF)",
    engine: "app/services/finance/dcf.py — enterprise_value_dcf(), sensitivity_grid()",
    status: "built-not-wired",
    note: "WACC build-up (CAPM cost of equity, after-tax cost of debt), an explicit FCFF forecast and a terminal growth rate are all required inputs. These are legitimately analyst assumptions (ESTIMATED provenance, editable) rather than filed facts — the engine is built and unit-tested against hand-calculated reference values, but needs an assumptions UI before it can show a number that isn't just invented for the demo.",
  },
];

function todayIso(): string {
  return new Date().toISOString().slice(0, 10);
}

function ReferenceMultiple({ metric }: { metric: CalculatedMetric }) {
  const { prefs } = usePreferences();
  return (
    <div className="rounded-md border border-rule bg-panel p-4">
      <div className="flex items-baseline justify-between gap-2">
        <p className="text-[13px] text-ink-3">{metric.label}</p>
        <ProvenanceBadge value="CALCULATED" />
      </div>
      <p className="num mt-1 text-[26px] font-semibold text-ink">
        {metric.value.toLocaleString(prefs.numberStyle === "indian" ? "en-IN" : "en-US", { maximumFractionDigits: 2 })}x
      </p>
      <p className="mt-2 text-[12px] text-ink-3">{metric.formula}</p>
    </div>
  );
}

function ValuationView({ view }: { view: DealView }) {
  const evMultiples = view.calculated.filter((m) => m.metric === "ev_to_revenue_trailing");

  return (
    <div className="space-y-6">
      <div className="rounded-md border border-rule bg-panel-sunk p-4 text-[13px] text-ink-2">
        Reference multiple from <span className="font-medium text-ink">{view.deal.name}</span>, as of {fmtDate(view.as_of)}.
      </div>

      {evMultiples.length > 0 ? (
        <div className="grid gap-3 sm:grid-cols-2">
          {evMultiples.map((m, i) => <ReferenceMultiple key={i} metric={m} />)}
        </div>
      ) : (
        <Empty title="No reference multiple available for this deal yet" />
      )}

      <section>
        <h2 className="text-[15px] font-semibold text-ink-2">Three valuation methods, three different real-data states</h2>
        <div className="mt-3 space-y-3">
          {METHODS.map((m) => (
            <div key={m.name} className="rounded-md border border-rule p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="font-medium text-ink">{m.name}</h3>
                <span
                  className="rounded-full border px-2 py-0.5 text-[12px]"
                  style={{
                    color: m.status === "real-data" ? "var(--ok)" : "var(--warn)",
                    borderColor: m.status === "real-data" ? "color-mix(in srgb, var(--ok) 45%, transparent)" : "color-mix(in srgb, var(--warn) 45%, transparent)",
                  }}
                >
                  {m.status === "real-data" ? "Real data, limited sample" : "Engine built, awaiting inputs"}
                </span>
              </div>
              <p className="mt-1 text-[12px] text-ink-3">{m.engine}</p>
              <p className="mt-2 text-[13px] text-ink-2">{m.note}</p>
            </div>
          ))}
        </div>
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

export default function ValuationPage() {
  const deals = useApi<DealSummary[]>("/api/v1/deals");
  const dealId = deals.status === "ready" ? deals.data[0]?.id : null;
  const view = useApi<DealView>(dealId ? `/api/v1/deals/${dealId}?as_of=${todayIso()}` : null);

  return (
    <div className="max-w-3xl space-y-6">
      <header>
        <p className="flex items-center gap-2 text-sm text-ink-2">
          <Scale className="h-4 w-4" aria-hidden /> Module 4 of 8
        </p>
        <h1 className="mt-1 text-[34px] font-semibold">Valuation Centre</h1>
        <p className="mt-2 max-w-[68ch] text-ink-2">
          DCF, comparable companies and precedent transactions — each with a deterministic, unit-tested engine. This
          page shows exactly which methods currently run on real sourced data versus which are built but waiting on
          inputs that would otherwise have to be fabricated.
        </p>
      </header>

      {(deals.status === "loading" || (dealId && view.status === "loading")) && <Loading label="Loading valuation data" />}
      {deals.status === "error" && <ErrorState message={deals.error} onRetry={deals.retry} />}
      {view.status === "error" && <ErrorState message={view.error} onRetry={view.retry} />}
      {!dealId && deals.status === "ready" && <Empty title="No case-study deal loaded yet" />}
      {view.status === "ready" && <ValuationView view={view.data} />}
    </div>
  );
}
