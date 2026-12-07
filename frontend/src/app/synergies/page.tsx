"use client";

import { useState } from "react";
import { Merge } from "lucide-react";
import type { DealSummary, SynergyAssumptions, SynergyResult } from "@/lib/api";
import { runAgents } from "@/lib/api";
import { usePreferences } from "@/lib/preferences";
import { useApi } from "@/lib/useApi";
import { AgentTrace } from "@/components/AgentTrace";
import { ProvenanceBadge } from "@/components/ProvenanceBadge";
import { Empty, ErrorState, Loading } from "@/components/States";

const DEFAULTS: SynergyAssumptions = {
  cost_synergies_annual: 50,
  revenue_synergies_annual: 30,
  revenue_synergy_margin: 0.3,
  ramp_schedule: [0.5, 0.8, 1.0],
  tax_rate: 0.25,
  discount_rate: 0.12,
};

function NumberField({ label, value, onChange, step = 1, suffix }: { label: string; value: number; onChange: (v: number) => void; step?: number; suffix?: string }) {
  return (
    <label className="block text-sm">
      <span className="text-ink-2">{label}</span>
      <div className="mt-1 flex items-center gap-1">
        <input
          type="number"
          step={step}
          value={value}
          onChange={(e) => onChange(Number(e.target.value))}
          className="num w-full rounded border border-rule-strong bg-panel-sunk px-2.5 py-1.5 outline-none focus-visible:ring-2 focus-visible:ring-accent"
        />
        {suffix && <span className="text-ink-3">{suffix}</span>}
      </div>
    </label>
  );
}

function ResultTable({ result }: { result: SynergyResult }) {
  const { prefs } = usePreferences();
  const fmt = (n: number) => n.toLocaleString(prefs.numberStyle === "indian" ? "en-IN" : "en-US", { maximumFractionDigits: 1 });
  return (
    <div className="overflow-x-auto rounded-md border border-rule">
      <table className="w-full text-sm">
        <thead className="bg-panel-sunk text-ink-3">
          <tr>
            <th className="px-3 py-2 text-left font-medium">Year</th>
            <th className="px-3 py-2 text-right font-medium">Ramp</th>
            <th className="px-3 py-2 text-right font-medium">Pretax</th>
            <th className="px-3 py-2 text-right font-medium">After-tax</th>
            <th className="px-3 py-2 text-right font-medium">PV</th>
          </tr>
        </thead>
        <tbody>
          {result.years.map((y) => (
            <tr key={y.year} className="border-t border-rule">
              <td className="px-3 py-2">{y.year}</td>
              <td className="num px-3 py-2 text-right">{(y.ramp_fraction * 100).toFixed(0)}%</td>
              <td className="num px-3 py-2 text-right">{fmt(y.pretax_synergies)}</td>
              <td className="num px-3 py-2 text-right">{fmt(y.after_tax_synergies)}</td>
              <td className="num px-3 py-2 text-right font-medium text-ink">{fmt(y.present_value)}</td>
            </tr>
          ))}
        </tbody>
        <tfoot>
          <tr className="border-t border-rule-strong bg-panel-sunk font-medium">
            <td className="px-3 py-2" colSpan={4}>
              Total present value
            </td>
            <td className="num px-3 py-2 text-right text-ink">{fmt(result.present_value)}</td>
          </tr>
        </tfoot>
      </table>
    </div>
  );
}

export default function SynergiesPage() {
  const deals = useApi<DealSummary[]>("/api/v1/deals");
  const dealId = deals.status === "ready" ? deals.data[0]?.id : null;

  const [assumptions, setAssumptions] = useState<SynergyAssumptions>(DEFAULTS);
  const [result, setResult] = useState<Awaited<ReturnType<typeof runAgents>> | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function setField<K extends keyof SynergyAssumptions>(key: K, value: SynergyAssumptions[K]) {
    setAssumptions((a) => ({ ...a, [key]: value }));
  }

  async function run() {
    if (!dealId) return;
    setLoading(true);
    setError(null);
    try {
      const r = await runAgents({ deal_id: dealId, synergy_assumptions: assumptions });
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
          <Merge className="h-4 w-4" aria-hidden /> Module 5 of 8
        </p>
        <h1 className="mt-1 text-[34px] font-semibold">Synergy Analysis</h1>
        <p className="mt-2 max-w-[68ch] text-ink-2">
          Edit the assumptions below and DEALIQ computes the present value deterministically — nothing here is a
          hidden default. Because the result rests on assumptions rather than a filed observation, it is tagged
          Estimated, and an agent only narrates the number it is given, never a different one.
        </p>
      </header>

      <div className="grid gap-3 rounded-md border border-rule bg-panel p-4 sm:grid-cols-2">
        <NumberField label="Cost synergies (annual run-rate)" value={assumptions.cost_synergies_annual} onChange={(v) => setField("cost_synergies_annual", v)} />
        <NumberField label="Revenue synergies (annual run-rate)" value={assumptions.revenue_synergies_annual} onChange={(v) => setField("revenue_synergies_annual", v)} />
        <NumberField label="Revenue synergy margin" value={assumptions.revenue_synergy_margin} onChange={(v) => setField("revenue_synergy_margin", v)} step={0.05} suffix="(0-1)" />
        <NumberField label="Tax rate" value={assumptions.tax_rate} onChange={(v) => setField("tax_rate", v)} step={0.01} suffix="(0-1)" />
        <NumberField label="Discount rate" value={assumptions.discount_rate} onChange={(v) => setField("discount_rate", v)} step={0.01} suffix="(0-1)" />
        <label className="block text-sm sm:col-span-2">
          <span className="text-ink-2">Ramp schedule (comma-separated fractions per year)</span>
          <input
            value={assumptions.ramp_schedule.join(", ")}
            onChange={(e) =>
              setField(
                "ramp_schedule",
                e.target.value.split(",").map((s) => Number(s.trim())).filter((n) => !Number.isNaN(n))
              )
            }
            className="num mt-1 w-full rounded border border-rule-strong bg-panel-sunk px-2.5 py-1.5 outline-none focus-visible:ring-2 focus-visible:ring-accent"
          />
        </label>
        <div className="sm:col-span-2">
          <button
            type="button"
            onClick={run}
            disabled={!dealId || loading}
            className="rounded bg-accent px-4 py-2 text-sm font-medium text-accent-ink disabled:opacity-50"
          >
            {loading ? "Computing…" : "Compute present value"}
          </button>
        </div>
      </div>

      {deals.status === "loading" && <Loading label="Loading deal" />}
      {deals.status === "error" && <ErrorState message={deals.error} onRetry={deals.retry} />}
      {loading && <Loading label="Computing" />}
      {error && <ErrorState message={error} onRetry={run} />}

      {!loading && !error && result?.synergy_result && (
        <div className="space-y-3">
          <div className="flex items-center gap-2">
            <h2 className="text-[15px] font-semibold text-ink-2">Result</h2>
            {result.synergy_provenance && <ProvenanceBadge value={result.synergy_provenance} />}
          </div>
          <ResultTable result={result.synergy_result} />
          {result.synergy_notes && <p className="rounded-md border border-rule bg-panel p-3 text-sm text-ink">{result.synergy_notes}</p>}
          <AgentTrace trace={result.agent_trace} />
        </div>
      )}
      {!loading && !error && result && !result.synergy_result && <AgentTrace trace={result.agent_trace} />}
      {!loading && !error && !result && (
        <Empty title="No synergy calculation run yet">Set the assumptions above and compute the present value.</Empty>
      )}
    </div>
  );
}
