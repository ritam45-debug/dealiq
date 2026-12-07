"use client";

import { useState } from "react";
import { ShieldAlert } from "lucide-react";
import type { DealSummary } from "@/lib/api";
import { runAgents } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { AgentTrace } from "@/components/AgentTrace";
import { ProvenanceBadge } from "@/components/ProvenanceBadge";
import { Empty, ErrorState, Loading } from "@/components/States";

export default function RiskPage() {
  const deals = useApi<DealSummary[]>("/api/v1/deals");
  const dealId = deals.status === "ready" ? deals.data[0]?.id : null;

  const [result, setResult] = useState<Awaited<ReturnType<typeof runAgents>> | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function run() {
    if (!dealId) return;
    setLoading(true);
    setError(null);
    try {
      const r = await runAgents({ deal_id: dealId });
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
          The Risk agent drafts a short, evidence-grounded brief from the deal&apos;s real data limitations and
          whatever other agents&apos; notes already ran &mdash; never a numeric risk score, since no scoring engine is
          built yet. Probability by impact scoring with evidence links is planned for a later phase.
        </p>
      </header>

      <button
        type="button"
        onClick={run}
        disabled={!dealId || loading}
        className="rounded bg-accent px-4 py-2 text-sm font-medium text-accent-ink disabled:opacity-50"
      >
        {loading ? "Drafting…" : "Draft risk brief"}
      </button>

      {deals.status === "loading" && <Loading label="Loading deal" />}
      {deals.status === "error" && <ErrorState message={deals.error} onRetry={deals.retry} />}
      {loading && <Loading label="Drafting" />}
      {error && <ErrorState message={error} onRetry={run} />}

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
        <Empty title="No risk brief drafted yet">Click above to draft one from the deal&apos;s real facts.</Empty>
      )}
    </div>
  );
}
