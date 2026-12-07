"use client";

import { useState } from "react";
import { Gavel, ShieldAlert } from "lucide-react";
import type { DealSummary } from "@/lib/api";
import { runAgents } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { AgentTrace } from "@/components/AgentTrace";
import { ProvenanceBadge } from "@/components/ProvenanceBadge";
import { Empty, ErrorState, Loading } from "@/components/States";

type RunResult = Awaited<ReturnType<typeof runAgents>>;

function NoteSection({ title, notes, provenance }: { title: string; notes: string | null; provenance: RunResult["risk_provenance"] }) {
  if (!notes) return null;
  return (
    <section>
      <div className="flex items-center gap-2">
        <h2 className="text-[15px] font-semibold text-ink-2">{title}</h2>
        {provenance && <ProvenanceBadge value={provenance} />}
      </div>
      <p className="mt-2 rounded-md border border-rule bg-panel p-4 text-sm text-ink">{notes}</p>
    </section>
  );
}

function HumanReviewBanner({ acknowledged, onAcknowledge }: { acknowledged: boolean; onAcknowledge: () => void }) {
  return (
    <section
      className={`rounded-md border p-4 text-sm ${
        acknowledged ? "border-rule bg-panel-sunk text-ink-3" : "border-amber-500/60 bg-amber-500/10 text-ink"
      }`}
    >
      <div className="flex items-start gap-2.5">
        <ShieldAlert className={`mt-0.5 h-4 w-4 flex-shrink-0 ${acknowledged ? "text-ink-3" : "text-amber-600"}`} aria-hidden />
        <div className="flex-1 space-y-2">
          <p className="font-medium">
            {acknowledged ? "Human review acknowledged" : "This recommendation requires human review before it drives a decision"}
          </p>
          <p className="text-ink-2">
            The Investment Committee agent&apos;s recommendation is AI-generated prose synthesizing whatever other
            agents actually ran &mdash; it is not a final word and must not be acted on without a qualified human
            reviewer signing off, same as any analyst memo. This flag is set automatically on every recommendation
            this agent produces; it cannot be bypassed.
          </p>
          {!acknowledged && (
            <button
              type="button"
              onClick={onAcknowledge}
              className="rounded border border-amber-600/60 bg-panel px-3 py-1.5 text-sm font-medium text-ink hover:bg-panel-sunk"
            >
              Mark as reviewed by a human
            </button>
          )}
        </div>
      </div>
    </section>
  );
}

export default function CommitteePage() {
  const deals = useApi<DealSummary[]>("/api/v1/deals");
  const dealId = deals.status === "ready" ? deals.data[0]?.id : null;

  const [result, setResult] = useState<RunResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [acknowledged, setAcknowledged] = useState(false);

  async function run() {
    if (!dealId) return;
    setLoading(true);
    setError(null);
    try {
      const r = await runAgents({ deal_id: dealId });
      setResult(r);
      setAcknowledged(false);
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
          <Gavel className="h-4 w-4" aria-hidden /> Module 8 of 8
        </p>
        <h1 className="mt-1 text-[34px] font-semibold">Investment Committee</h1>
        <p className="mt-2 max-w-[68ch] text-ink-2">
          Runs the full 10-agent pipeline and assembles whatever notes actually ran into a recommendation. The
          Investment Committee agent names exactly which agents&apos; output it had — it never implies a fuller
          analysis happened than it actually got. For a recommendation that reflects Synergy or Structuring numbers
          too, set those assumptions on their own pages first, then run the full pipeline from there.
        </p>
      </header>

      <button
        type="button"
        onClick={run}
        disabled={!dealId || loading}
        className="rounded bg-accent px-4 py-2 text-sm font-medium text-accent-ink disabled:opacity-50"
      >
        {loading ? "Running…" : "Run full pipeline"}
      </button>

      {deals.status === "loading" && <Loading label="Loading deal" />}
      {deals.status === "error" && <ErrorState message={deals.error} onRetry={deals.retry} />}
      {loading && <Loading label="Running the agent pipeline" />}
      {error && <ErrorState message={error} onRetry={run} />}

      {!loading && !error && result && (
        <div className="space-y-5">
          {result.requires_human_review && (
            <HumanReviewBanner acknowledged={acknowledged} onAcknowledge={() => setAcknowledged(true)} />
          )}

          {result.investment_committee_recommendation && (
            <section className="rounded-md border border-rule-strong bg-panel p-4">
              <div className="flex items-center gap-2">
                <h2 className="text-[16px] font-semibold text-ink">Recommendation</h2>
                {result.investment_committee_provenance && <ProvenanceBadge value={result.investment_committee_provenance} />}
              </div>
              <p className="mt-2 text-ink">{result.investment_committee_recommendation}</p>
            </section>
          )}

          <NoteSection title="Research" notes={result.research_brief} provenance={result.research_provenance} />
          <NoteSection title="Synergy" notes={result.synergy_notes} provenance={result.synergy_provenance} />
          <NoteSection title="Risk" notes={result.risk_notes} provenance={result.risk_provenance} />
          <NoteSection title="Structuring" notes={result.structuring_notes} provenance={result.structuring_provenance} />
          <NoteSection title="Devil's Advocate critique" notes={result.devils_advocate_notes} provenance={result.devils_advocate_provenance} />

          {!result.investment_committee_recommendation && (
            <Empty title="No recommendation yet">
              Not enough agent output ran this time for the Investment Committee to synthesize a recommendation.
            </Empty>
          )}

          <AgentTrace trace={result.agent_trace} />
        </div>
      )}
      {!loading && !error && !result && (
        <Empty title="No pipeline run yet">Click above to run Research, Risk, Devil&apos;s Advocate and Investment Committee on the loaded deal.</Empty>
      )}
    </div>
  );
}
