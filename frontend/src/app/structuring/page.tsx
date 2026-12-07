"use client";

import { useState } from "react";
import { Layers } from "lucide-react";
import type { DealSummary, ProFormaAssumptions, StructuringAssumptions, StructuringResult } from "@/lib/api";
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

const DEFAULT_PRO_FORMA: ProFormaAssumptions = {
  acquirer_assets: 20000,
  acquirer_liabilities: 8000,
  target_assets: 6000,
  target_liabilities: 2000,
  new_equity_issued: 0,
  new_debt_raised: 5100,
  combined_ebit: 2400,
  invested_capital: 18000,
  annual_after_tax_cash_flow: 900,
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
  const hasBalanceSheet = result.pro_forma_equity != null;
  return (
    <div className="space-y-3">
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

      {hasBalanceSheet && (
        <div className="grid gap-3 sm:grid-cols-2">
          <div className="rounded-md border border-rule bg-panel p-4">
            <p className="text-[13px] text-ink-3">Goodwill</p>
            <p className="num mt-1 text-[20px] font-semibold text-ink">{fmt(result.goodwill!)}</p>
          </div>
          <div className="rounded-md border border-rule bg-panel p-4">
            <p className="text-[13px] text-ink-3">Pro forma equity</p>
            <p className="num mt-1 text-[20px] font-semibold text-ink">{fmt(result.pro_forma_equity!)}</p>
          </div>
          <div className="rounded-md border border-rule bg-panel p-4">
            <p className="text-[13px] text-ink-3">Pro forma total assets</p>
            <p className="num mt-1 text-[20px] font-semibold text-ink">{fmt(result.pro_forma_total_assets!)}</p>
          </div>
          <div className="rounded-md border border-rule bg-panel p-4">
            <p className="text-[13px] text-ink-3">Pro forma total liabilities</p>
            <p className="num mt-1 text-[20px] font-semibold text-ink">{fmt(result.pro_forma_total_liabilities!)}</p>
          </div>
        </div>
      )}

      {(result.roic != null || result.payback_years != null) && (
        <div className="grid gap-3 sm:grid-cols-2">
          {result.roic != null && (
            <div className="rounded-md border border-rule bg-panel p-4">
              <p className="text-[13px] text-ink-3">ROIC</p>
              <p className="num mt-1 text-[22px] font-semibold text-ink">{(result.roic * 100).toFixed(2)}%</p>
            </div>
          )}
          {result.payback_years != null && (
            <div className="rounded-md border border-rule bg-panel p-4">
              <p className="text-[13px] text-ink-3">Payback period</p>
              <p className="num mt-1 text-[22px] font-semibold text-ink">{result.payback_years.toFixed(2)} yrs</p>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

export default function StructuringPage() {
  const deals = useApi<DealSummary[]>("/api/v1/deals");
  const dealId = deals.status === "ready" ? deals.data[0]?.id : null;

  const [assumptions, setAssumptions] = useState<StructuringAssumptions>(DEFAULTS);
  const [includeProForma, setIncludeProForma] = useState(false);
  const [proForma, setProForma] = useState<ProFormaAssumptions>(DEFAULT_PRO_FORMA);
  const [result, setResult] = useState<Awaited<ReturnType<typeof runAgents>> | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function setField<K extends keyof StructuringAssumptions>(key: K, value: number) {
    setAssumptions((a) => ({ ...a, [key]: value }));
  }

  function setProFormaField<K extends keyof ProFormaAssumptions>(key: K, value: number) {
    setProForma((p) => ({ ...p, [key]: value }));
  }

  async function run() {
    if (!dealId) return;
    setLoading(true);
    setError(null);
    try {
      // Treat a 0 in the optional ROIC/payback fields as "not supplied" rather than a
      // literal zero — zero EBIT/invested-capital/cash-flow would otherwise reach the
      // backend as a real (and for invested_capital, rejected) figure instead of being
      // skipped the way an empty field is meant to be.
      const cleanedProForma: ProFormaAssumptions = {
        ...proForma,
        combined_ebit: proForma.combined_ebit ? proForma.combined_ebit : null,
        invested_capital: proForma.invested_capital ? proForma.invested_capital : null,
        annual_after_tax_cash_flow: proForma.annual_after_tax_cash_flow ? proForma.annual_after_tax_cash_flow : null,
      };
      const body: StructuringAssumptions = includeProForma ? { ...assumptions, pro_forma: cleanedProForma } : assumptions;
      const r = await runAgents({ deal_id: dealId, structuring_assumptions: body });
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

      <div className="rounded-md border border-rule bg-panel p-4">
        <label className="flex items-center gap-2 text-sm font-medium text-ink">
          <input
            type="checkbox"
            checked={includeProForma}
            onChange={(e) => setIncludeProForma(e.target.checked)}
            className="h-4 w-4 rounded border-rule-strong"
          />
          Also compute pro forma balance sheet, ROIC and payback
        </label>
        {includeProForma && (
          <div className="mt-3 grid gap-3 sm:grid-cols-2">
            <NumberField label="Acquirer total assets" value={proForma.acquirer_assets} onChange={(v) => setProFormaField("acquirer_assets", v)} />
            <NumberField label="Acquirer total liabilities" value={proForma.acquirer_liabilities} onChange={(v) => setProFormaField("acquirer_liabilities", v)} />
            <NumberField label="Target total assets" value={proForma.target_assets} onChange={(v) => setProFormaField("target_assets", v)} />
            <NumberField label="Target total liabilities" value={proForma.target_liabilities} onChange={(v) => setProFormaField("target_liabilities", v)} />
            <NumberField label="New equity issued (value)" value={proForma.new_equity_issued ?? 0} onChange={(v) => setProFormaField("new_equity_issued", v)} />
            <NumberField label="New debt raised" value={proForma.new_debt_raised ?? 0} onChange={(v) => setProFormaField("new_debt_raised", v)} />
            <NumberField
              label="Combined EBIT (for ROIC, optional)"
              value={proForma.combined_ebit ?? 0}
              onChange={(v) => setProFormaField("combined_ebit", v)}
            />
            <NumberField
              label="Invested capital (for ROIC, optional)"
              value={proForma.invested_capital ?? 0}
              onChange={(v) => setProFormaField("invested_capital", v)}
            />
            <NumberField
              label="Annual after-tax cash flow (for payback, optional)"
              value={proForma.annual_after_tax_cash_flow ?? 0}
              onChange={(v) => setProFormaField("annual_after_tax_cash_flow", v)}
            />
          </div>
        )}
        <p className="mt-2 text-[12px] text-ink-3">
          The balance sheet computes from the fields above alone. ROIC needs both EBIT and invested capital supplied;
          payback needs the annual cash flow — leave either pair blank (zero) to skip just that figure.
        </p>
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
