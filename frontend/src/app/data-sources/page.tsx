"use client";

import { ExternalLink } from "lucide-react";
import type { Source } from "@/lib/api";
import { fmtDate, TIER_LABEL } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { PROVENANCE_ORDER, ProvenanceBadge, provenanceMeta } from "@/components/ProvenanceBadge";
import { Empty, ErrorState, Loading } from "@/components/States";

export default function DataSourcesPage() {
  const sources = useApi<Source[]>("/api/v1/sources");

  return (
    <div className="max-w-5xl space-y-6">
      <header>
        <h1 className="text-[34px] font-semibold">Data sources</h1>
        <p className="mt-2 max-w-[70ch] text-ink-2">
          Every figure in DEALIQ points to one of these sources. Official filings rank first; a figure can only be
          marked Verified if it comes from a tier 1 or tier 2 source.
        </p>
      </header>

      <section className="rounded-md border border-rule bg-panel p-5">
        <h2 className="text-[16px] font-semibold">How to read the badges</h2>
        <dl className="mt-3 grid gap-x-6 gap-y-3 sm:grid-cols-2">
          {PROVENANCE_ORDER.map((p) => (
            <div key={p} className="flex items-start gap-3">
              <dt className="w-28 shrink-0"><ProvenanceBadge value={p} /></dt>
              <dd className="text-sm text-ink-2">{provenanceMeta(p).meaning}.</dd>
            </div>
          ))}
        </dl>
      </section>

      <section className="rounded-md border border-rule bg-panel p-5">
        <h2 className="text-[16px] font-semibold">Registered sources</h2>
        {sources.status === "loading" && <Loading label="Loading sources" />}
        {sources.status === "error" && <div className="mt-3"><ErrorState message={sources.error} onRetry={sources.retry} /></div>}
        {sources.status === "ready" && sources.data.length === 0 && <div className="mt-3"><Empty title="No sources registered" /></div>}
        {sources.status === "ready" && sources.data.length > 0 && (
          <div className="mt-2 overflow-x-auto">
            <table className="w-full min-w-[720px] text-sm">
              <thead>
                <tr className="border-b border-rule-strong text-left text-ink-3">
                  <th className="py-1.5 pr-3 font-medium">Tier</th>
                  <th className="py-1.5 pr-3 font-medium">Document</th>
                  <th className="py-1.5 pr-3 font-medium">Published</th>
                  <th className="py-1.5 font-medium">Retrieved</th>
                </tr>
              </thead>
              <tbody>
                {sources.data.map((s) => (
                  <tr key={s.id} className="border-b border-rule align-top">
                    <td className="py-2.5 pr-3 whitespace-nowrap">
                      <span className="num font-medium">{s.tier}</span>{" "}
                      <span className="text-ink-3">{TIER_LABEL[s.tier]}</span>
                    </td>
                    <td className="py-2.5 pr-3">
                      <a href={s.url} target="_blank" rel="noopener noreferrer" className="inline-flex items-start gap-1 font-medium underline decoration-rule-strong underline-offset-2 hover:decoration-ink">
                        {s.title}
                        <ExternalLink className="mt-1 h-3 w-3 shrink-0" aria-hidden />
                      </a>
                      <p className="text-ink-3">{s.publisher}</p>
                      {s.notes && <p className="text-ink-3">{s.notes}</p>}
                    </td>
                    <td className="num py-2.5 pr-3 whitespace-nowrap">{fmtDate(s.published_on)}</td>
                    <td className="num py-2.5 whitespace-nowrap text-ink-2">{fmtDate(s.retrieved_on)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
