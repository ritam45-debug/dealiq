"use client";

import { useState } from "react";
import { Layers } from "lucide-react";
import type { DealSummary, StructuringAssumptions, StructuringResult } from "@/lib/api";
import { runAgents } from "@/lib/api";
import { usePreferences } from "@/lib/preferences";
import { useApi } from "@/lib/useApi";
import { AgentTrace } from "@/components/AgentTrace";
import { ProvenanceBadge } from "@/components/ProvenanceBadge";
import { Empty, ErrorState, Loading } from "@/components/States";

const DEFAULTS: StructuringAssumptions = {
  acquirer_net_income: 1500,
  acquirer_shares_outstanding: 9000,
  target_net_income: 60,
  cash_consideration: 5100,
  new_shares_issued: 0,
  financing_rate: 0.08,
  tax_rate: 0.25,
  pretax_synergies_annual: 0,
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

function ResultCards({ result }: { result: StructuringResult }) {
  const { prefs } = usePreferences();
  const fmt = (n: number) => n.toLocaleString(prefs.numberStyle === "indian" ? "en-IN" : "en-US", { maximumFractionDigits: 3 });
  const accretive = result.accretion_dilution_pct >= 0;
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      <div className="rounded-md border border-rule bg-panel p-4">
        <p className="text-[13px] text-ink-3">Standalone acquirer EPS</p>
        <p className="num mt-1 text-[22px] font-semibold text-ink">{fmt(result.standalone_eps)}</p>
      </div>
      <div className="rounded-md border border-rule bg-panel p-4">
        <p className="text-[13px] text-ink-3">Pro forma EPS</p>
        <p className="num mt-1 text-[22px] font-semibold text-ink">{fmt(result.pro_forma_eps)}</p>
      </div>
      <div className="rounded-md border border-rule-strong bg-panel p-4 sm:col-span-2">
        <p className="text-[13px] text-ink-3">{accretive ? "Accretive" : "Dilutive"} by</p>
        <p className="num mt-1 text-[28px] font-semibold" style={{ color: accretive ? "var(--ok)" : "var(--danger)" }}>
          {(Math.abs(result.accretion_dilution_pct) * 100).toFixed(2)}%
        </p>
        <p className="mt-2 text-[12px] text-ink-3">
          Pro forma net income {fmt(result.pro_forma_net_income)} over {fmt(result.pro_forma_shares_outstanding)} shares.
        </p>
      </div>
    </div>
  );
}

export default function StructuringPage() {
  const deals = useApi<DealSummary[]>("/api/v1/deals");
  const dealId = deals.status === "ready" ? deals.data[0]?.id : null;

  const [assumptions, setAssumptions] = useState<StructuringAssumptions>(DEFAULTS);
  const [result, setResult] = useState<Awaited<ReturnType<typeof runAgents>> | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function setField<K extends keyof StructuringAssumptions>(key: K, value: number) {
    setAssumptions((a) => ({ ...a, [key]: value }));
  }

  async function run() {
    if (!dealId) return;
    setLoading(true);
    setError(null);
    try {
      const r = await runAgents({ deal_id: dealId, structuring_assumptions: assumptions });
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
          <Layers className="h-4 w-4" aria-hidden /> Module 7 of 8
        </p>
        <h1 className="mt-1 text-[34px] font-semibold">Deal Structuring</h1>
        <p className="mt-2 max-w-[68ch] text-ink-2">
          Edit the consideration mix and financing assumptions below and DEALIQ runs the standard combination-
          accounting EPS walk deterministically. The result is tagged Calculated when every input is a plain figure
          you supplied, or Estimated if you fed in a synergy number, since it then inherits that less-certain input.
        </p>
      </header>

      <div className="grid gap-3 rounded-md border border-rule bg-panel p-4 sm:grid-cols-2">
        <NumberField label="Acquirer net income" value={assumptions.acquirer_net_income} onChange={(v) => setField("acquirer_net_income", v)} />
        <NumberField label="Acquirer shares outstanding" value={assumptions.acquirer_shares_outstanding} onChange={(v) => setField("acquirer_shares_outstanding", v)} />
        <NumberField label="Target net income" value={assumptions.target_net_income} onChange={(v) => setField("target_net_income", v)} />
        <NumberField label="Cash consideration" value={assumptions.cash_consideration} onChange={(v) => setField("cash_consideration", v)} />
        <NumberField label="New shares issued" value={assumptions.new_shares_issued ?? 0} onChange={(v) => setField("new_shares_issued", v)} />
        <NumberField label="Financing rate" value={assumptions.financing_rate ?? 0} onChange={(v) => setField("financing_rate", v)} step={0.01} suffix="(0-1)" />
        <NumberField label="Tax rate" value={assumptions.tax_rate} onChange={(v) => setField("tax_rate", v)} step={0.01} suffix="(0-1)" />
        <NumberField label="Pretax synergies (annual, optional)" value={assumptions.pretax_synergies_annual ?? 0} onChange={(v) => setField("pretax_synergies_annual", v)} />
        <div className="sm:col-span-2">
          <button
            type="button"
            onClick={run}
            disabled={!dealId || loading}
            className="rounded bg-accent px-4 py-2 text-sm font-medium text-accent-ink disabled:opacity-50"
          >
            {loading ? "Computing…" : "Compute accretion/dilution"}
          </button>
        </div>
      </div>

      {deals.status === "loading" && <Loading label="Loading deal" />}
      {deals.status === "error" && <ErrorState message={deals.error} onRetry={deals.retry} />}
      {loading && <Loading label="Computing" />}
      {error && <ErrorState message={error} onRetry={run} />}

      {!loading && !error && result?.structuring_result && (
        <div className="space-y-3">
          <div className="flex items-center gap-2">
            <h2 className="text-[15px] font-semibold text-ink-2">Result</h2>
            {result.structuring_provenance && <ProvenanceBadge value={result.structuring_provenance} />}
          </div>
          <ResultCards result={result.structuring_result} />
          {result.structuring_notes && <p className="rounded-md border border-rule bg-panel p-3 text-sm text-ink">{result.structuring_notes}</p>}
          <AgentTrace trace={result.agent_trace} />
        </div>
      )}
      {!loading && !error && result && !result.structuring_result && <AgentTrace trace={result.agent_trace} />}
      {!loading && !error && !result && (
        <Empty title="No structuring calculation run yet">Set the assumptions above and compute EPS accretion/dilution.</Empty>
      )}
    </div>
  );
}
