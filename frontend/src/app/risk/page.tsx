"use client";

import { useState } from "react";
import { Plus, ShieldAlert, Trash2 } from "lucide-react";
import type { DealSummary, RiskAssumptions, RiskItem, RiskScoreResult } from "@/lib/api";
import { runAgents } from "@/lib/api";
import { usePreferences } from "@/lib/preferences";
import { useApi } from "@/lib/useApi";
import { AgentTrace } from "@/components/AgentTrace";
import { ProvenanceBadge } from "@/components/ProvenanceBadge";
import { Empty, ErrorState, Loading } from "@/components/States";

const DEFAULT_ITEMS: RiskItem[] = [
  { name: "Regulatory approval delay", category: "Regulatory", probability: 0.2, impact_amount: 1000 },
  { name: "Integration failure", category: "Operational", probability: 0.4, impact_amount: 300, mitigation: "100-day integration plan" },
];

const SEVERITY_STYLES: Record<RiskScoreResult["overall_severity"], string> = {
  low: "bg-panel-sunk text-ink-2",
  medium: "bg-amber-500/10 text-amber-600 dark:text-amber-400",
  high: "bg-orange-500/10 text-orange-600 dark:text-orange-400",
  critical: "bg-red-500/10 text-red-600 dark:text-red-400",
};

function SeverityBadge({ severity }: { severity: RiskScoreResult["overall_severity"] }) {
  return (
    <span className={`rounded px-2 py-0.5 text-xs font-medium capitalize ${SEVERITY_STYLES[severity]}`}>{severity}</span>
  );
}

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

function RiskScoreTable({ result }: { result: RiskScoreResult }) {
  const { prefs } = usePreferences();
  const fmt = (n: number) => n.toLocaleString(prefs.numberStyle === "indian" ? "en-IN" : "en-US", { maximumFractionDigits: 1 });
  return (
    <div className="overflow-x-auto rounded-md border border-rule">
      <table className="w-full text-sm">
        <thead className="bg-panel-sunk text-ink-3">
          <tr>
            <th className="px-3 py-2 text-left font-medium">Risk</th>
            <th className="px-3 py-2 text-left font-medium">Category</th>
            <th className="px-3 py-2 text-right font-medium">Probability</th>
            <th className="px-3 py-2 text-right font-medium">Impact</th>
            <th className="px-3 py-2 text-right font-medium">Expected loss</th>
            <th className="px-3 py-2 text-right font-medium">Exposure</th>
            <th className="px-3 py-2 text-left font-medium">Severity</th>
          </tr>
        </thead>
        <tbody>
          {result.risks.map((r) => (
            <tr key={r.name} className="border-t border-rule align-top">
              <td className="px-3 py-2">
                <div>{r.name}</div>
                {r.mitigation && <div className="mt-0.5 text-xs text-ink-3">Mitigation: {r.mitigation}</div>}
              </td>
              <td className="px-3 py-2 text-ink-2">{r.category}</td>
              <td className="num px-3 py-2 text-right">{(r.probability * 100).toFixed(0)}%</td>
              <td className="num px-3 py-2 text-right">{fmt(r.impact_amount)}</td>
              <td className="num px-3 py-2 text-right font-medium text-ink">{fmt(r.expected_loss)}</td>
              <td className="num px-3 py-2 text-right">{(r.exposure_pct * 100).toFixed(1)}%</td>
              <td className="px-3 py-2">
                <SeverityBadge severity={r.severity} />
              </td>
            </tr>
          ))}
        </tbody>
        <tfoot>
          <tr className="border-t border-rule-strong bg-panel-sunk font-medium">
            <td className="px-3 py-2" colSpan={4}>
              Total expected loss
            </td>
            <td className="num px-3 py-2 text-right text-ink">{fmt(result.total_expected_loss)}</td>
            <td className="num px-3 py-2 text-right">{(result.total_exposure_pct * 100).toFixed(1)}%</td>
            <td className="px-3 py-2">
              <SeverityBadge severity={result.overall_severity} />
            </td>
          </tr>
        </tfoot>
      </table>
    </div>
  );
}

export default function RiskPage() {
  const deals = useApi<DealSummary[]>("/api/v1/deals");
  const dealId = deals.status === "ready" ? deals.data[0]?.id : null;

  const [dealValue, setDealValue] = useState(1000);
  const [items, setItems] = useState<RiskItem[]>(DEFAULT_ITEMS);
  const [result, setResult] = useState<Awaited<ReturnType<typeof runAgents>> | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function setItem(index: number, patch: Partial<RiskItem>) {
    setItems((list) => list.map((it, i) => (i === index ? { ...it, ...patch } : it)));
  }

  function addItem() {
    setItems((list) => [...list, { name: "", category: "Other", probability: 0.1, impact_amount: 0 }]);
  }

  function removeItem(index: number) {
    setItems((list) => list.filter((_, i) => i !== index));
  }

  async function run() {
    if (!dealId) return;
    setLoading(true);
    setError(null);
    try {
      const validItems = items.filter((it) => it.name.trim().length > 0);
      const risk_assumptions: RiskAssumptions | undefined =
        validItems.length > 0 ? { deal_value: dealValue, items: validItems } : undefined;
      const r = await runAgents({ deal_id: dealId, risk_assumptions });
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
          <ShieldAlert className="h-4 w-4" aria-hidden /> Module 6 of 8
        </p>
        <h1 className="mt-1 text-[34px] font-semibold">Risk Intelligence</h1>
        <p className="mt-2 max-w-[68ch] text-ink-2">
          List named risks with a probability and a dollar impact, and DEALIQ computes expected loss and severity
          deterministically &mdash; probability times impact, never an LLM&apos;s guess at a number. The Risk agent
          then drafts a short brief grounded in that computed score plus the deal&apos;s real data limitations.
          Leave the list empty to get only the narrative brief.
        </p>
      </header>

      <div className="space-y-3 rounded-md border border-rule bg-panel p-4">
        <NumberField label="Deal value (for exposure %)" value={dealValue} onChange={setDealValue} step={10} />

        <div className="space-y-3">
          {items.map((item, i) => (
            <div key={i} className="grid gap-2 rounded border border-rule-strong bg-panel-sunk p-3 sm:grid-cols-[2fr_1fr_1fr_1fr_auto]">
              <label className="block text-sm">
                <span className="text-ink-2">Risk name</span>
                <input
                  value={item.name}
                  onChange={(e) => setItem(i, { name: e.target.value })}
                  className="mt-1 w-full rounded border border-rule-strong bg-panel px-2.5 py-1.5 outline-none focus-visible:ring-2 focus-visible:ring-accent"
                />
              </label>
              <label className="block text-sm">
                <span className="text-ink-2">Category</span>
                <input
                  value={item.category}
                  onChange={(e) => setItem(i, { category: e.target.value })}
                  className="mt-1 w-full rounded border border-rule-strong bg-panel px-2.5 py-1.5 outline-none focus-visible:ring-2 focus-visible:ring-accent"
                />
              </label>
              <NumberField label="Probability (0-1)" value={item.probability} onChange={(v) => setItem(i, { probability: v })} step={0.05} />
              <NumberField label="Impact amount" value={item.impact_amount} onChange={(v) => setItem(i, { impact_amount: v })} step={10} />
              <div className="flex items-end justify-end">
                <button
                  type="button"
                  onClick={() => removeItem(i)}
                  aria-label={`Remove ${item.name || "risk"}`}
                  className="rounded p-2 text-ink-3 hover:bg-panel hover:text-ink"
                >
                  <Trash2 className="h-4 w-4" aria-hidden />
                </button>
              </div>
            </div>
          ))}
        </div>

        <button
          type="button"
          onClick={addItem}
          className="flex items-center gap-1.5 rounded border border-rule-strong px-3 py-1.5 text-sm text-ink-2 hover:bg-panel-sunk"
        >
          <Plus className="h-4 w-4" aria-hidden /> Add risk
        </button>

        <div>
          <button
            type="button"
            onClick={run}
            disabled={!dealId || loading}
            className="rounded bg-accent px-4 py-2 text-sm font-medium text-accent-ink disabled:opacity-50"
          >
            {loading ? "Scoring…" : "Score risks & draft brief"}
          </button>
        </div>
      </div>

      {deals.status === "loading" && <Loading label="Loading deal" />}
      {deals.status === "error" && <ErrorState message={deals.error} onRetry={deals.retry} />}
      {loading && <Loading label="Scoring" />}
      {error && <ErrorState message={error} onRetry={run} />}

      {!loading && !error && result?.risk_score && (
        <div className="space-y-3">
          <div className="flex items-center gap-2">
            <h2 className="text-[15px] font-semibold text-ink-2">Expected-loss score</h2>
            {result.risk_score_provenance && <ProvenanceBadge value={result.risk_score_provenance} />}
          </div>
          <RiskScoreTable result={result.risk_score} />
        </div>
      )}

      {!loading && !error && result?.risk_notes && (
        <div className="space-y-3">
          <div className="flex items-center gap-2">
            <h2 className="text-[15px] font-semibold text-ink-2">Risk brief</h2>
            {result.risk_provenance && <ProvenanceBadge value={result.risk_provenance} />}
          </div>
          <p className="rounded-md border border-rule bg-panel p-4 text-sm text-ink">{result.risk_notes}</p>
          <AgentTrace trace={result.agent_trace} />
        </div>
      )}
      {!loading && !error && result && !result.risk_notes && <AgentTrace trace={result.agent_trace} />}
      {!loading && !error && !result && (
        <Empty title="No risk analysis run yet">Add risks above (or leave the list empty) and run the Risk agent.</Empty>
      )}
    </div>
  );
}
