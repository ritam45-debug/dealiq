"use client";

import { useCallback, useMemo, useState } from "react";
import { ExternalLink } from "lucide-react";
import type { DealSummary, DealView, Observation, Source } from "@/lib/api";
import { fmtDate, fmtNumber, fmtObservation, TIER_LABEL } from "@/lib/format";
import { usePreferences } from "@/lib/preferences";
import { useApi } from "@/lib/useApi";
import { ProvenanceBadge } from "@/components/ProvenanceBadge";
import { RevenueChart } from "@/components/RevenueChart";
import { TimeRail } from "@/components/TimeRail";
import { Empty, ErrorState, Loading } from "@/components/States";

const VERIFICATION_NOTE: Record<Observation["verification"], string> = {
  analyst_confirmed: "Checked against the source page",
  auto_extracted: "Auto-extracted; page check pending",
  unverified: "Not yet verified",
};

const todayIso = () => new Date().toISOString().slice(0, 10);

function SourceLink({ source, page }: { source?: Source; page: number | null }) {
  if (!source) return <span className="text-danger">Source missing</span>;
  return (
    <a
      href={source.url}
      target="_blank"
      rel="noopener noreferrer"
      className="inline-flex items-center gap-1 text-ink-2 underline decoration-rule-strong underline-offset-2 hover:text-ink"
      title={`${source.title} — ${source.publisher}, published ${fmtDate(source.published_on)}`}
    >
      Tier {source.tier}
      {page ? `, p. ${page}` : ""}
      <ExternalLink className="h-3 w-3" aria-hidden />
    </a>
  );
}

function ObservationTable({ title, rows, sources, caption }: { title: string; rows: Observation[]; sources: Record<string, Source>; caption?: string }) {
  const { prefs } = usePreferences();
  if (rows.length === 0) return null;
  return (
    <div>
      <h3 className="text-[16px] font-semibold">{title}</h3>
      {caption && <p className="mt-0.5 text-sm text-ink-3">{caption}</p>}
      <div className="mt-2 overflow-x-auto">
        <table className="w-full min-w-[560px] text-sm">
          <thead>
            <tr className="border-b border-rule-strong text-left text-ink-3">
              <th className="py-1.5 pr-3 font-medium">Item</th>
              <th className="py-1.5 pr-3 font-medium">Period</th>
              <th className="py-1.5 pr-3 text-right font-medium">Value</th>
              <th className="py-1.5 pr-3 font-medium">Provenance</th>
              <th className="py-1.5 font-medium">Source</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((o) => (
              <tr key={o.id} className="border-b border-rule align-top">
                <td className="py-2 pr-3">
                  {o.label}
                  {o.note && <p className="text-[13px] text-ink-3">{o.note}</p>}
                </td>
                <td className="num py-2 pr-3 whitespace-nowrap text-ink-2">{/^\d{4}-/.test(o.period) ? fmtDate(o.period) : o.period}</td>
                <td className="num py-2 pr-3 text-right font-medium whitespace-nowrap">{fmtObservation(o, prefs.numberStyle)}</td>
                <td className="py-2 pr-3 whitespace-nowrap">
                  <ProvenanceBadge value={o.provenance} />
                  {o.verification !== "analyst_confirmed" && (
                    <span className="ml-1 text-ink-3" title={VERIFICATION_NOTE[o.verification]} aria-label={VERIFICATION_NOTE[o.verification]}>*</span>
                  )}
                </td>
                <td className="py-2 whitespace-nowrap"><SourceLink source={sources[o.source_id]} page={o.source_page} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {rows.some((o) => o.verification !== "analyst_confirmed") && (
        <p className="mt-2 text-[13px] text-ink-3">* Extracted automatically from the source document; an analyst has not yet checked it against the page.</p>
      )}
    </div>
  );
}

function DealWorkspace({ dealId }: { dealId: string }) {
  const { prefs } = usePreferences();
  const today = useMemo(todayIso, []);
  const [asOf, setAsOf] = useState<string | null>(null);
  const view = useApi<DealView>(`/api/v1/deals/${dealId}${asOf ? `?as_of=${asOf}` : ""}`);
  const onChange = useCallback((d: string) => setAsOf(d), []);

  if (view.status === "loading") return <Loading label="Loading deal" />;
  if (view.status === "error") return <ErrorState message={view.error} onRetry={view.retry} />;
  const v = view.data;
  const sources = Object.fromEntries(v.sources.map((s) => [s.id, s]));
  const deal = v.observations.filter((o) => o.basis === "transaction" || o.metric === "equity_shares_outstanding");
  const fin = v.observations.filter((o) => !deal.includes(o));

  return (
    <div className="space-y-6">
      <header className="max-w-4xl">
        <p className="text-sm text-ink-2">
          Case study, announced <span className="num">{fmtDate(v.deal.announced_on)}</span>
        </p>
        <h1 className="mt-1 text-[34px] font-semibold sm:text-[40px]">
          {v.acquirer.short_name} <span className="font-medium text-ink-3">acquires</span> {v.target.short_name}
        </h1>
        <p className="mt-2 max-w-[72ch] text-ink-2">{v.deal.summary}</p>
        <dl className="mt-4 flex flex-wrap gap-x-8 gap-y-2 text-sm">
          <div><dt className="text-ink-3">Acquirer</dt><dd>{v.acquirer.legal_name}{v.acquirer.nse_symbol && <span className="text-ink-3"> (NSE: {v.acquirer.nse_symbol})</span>}</dd></div>
          <div><dt className="text-ink-3">Target</dt><dd>{v.target.legal_name} <span className="text-ink-3">(private)</span></dd></div>
          {v.target.brands.length > 0 && <div><dt className="text-ink-3">Brands</dt><dd>{v.target.brands.join(", ")}</dd></div>}
        </dl>
      </header>

      <TimeRail
        announcedOn={v.deal.announced_on}
        today={today}
        asOf={v.as_of}
        events={v.events}
        hiddenCount={v.excluded_after_as_of}
        onChange={onChange}
      />

      {v.observations.length === 0 ? (
        <Empty title={`No sourced figures were public on ${fmtDate(v.as_of)}`}>Move the marker to the announcement date or later.</Empty>
      ) : (
        <div className="grid gap-6 xl:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
          <section className="space-y-6 rounded-md border border-rule bg-panel p-5">
            <ObservationTable title="Transaction terms" rows={deal} sources={sources} />
            <ObservationTable
              title="Target financials"
              rows={fin}
              sources={sources}
              caption="Capital Foods only, as disclosed by Tata Consumer. Never combined with Tata Consumer consolidated figures."
            />
          </section>

          <div className="space-y-6">
            <section className="rounded-md border border-rule bg-panel p-5">
              <h3 className="text-[16px] font-semibold">Calculated from the figures shown</h3>
              {v.calculated.length === 0 ? (
                <p className="mt-2 text-sm text-ink-3">Not enough sourced inputs on this date.</p>
              ) : (
                <ul className="mt-3 divide-y divide-rule">
                  {v.calculated.map((c) => (
                    <li key={c.metric + c.label} className="flex items-start justify-between gap-4 py-2.5">
                      <div>
                        <p>{c.label}</p>
                        <p className="text-[13px] text-ink-3">{c.formula}</p>
                      </div>
                      <div className="text-right">
                        <p className="num text-[20px] font-semibold leading-tight">
                          {c.unit === "x" ? `${fmtNumber(c.value, prefs.numberStyle, 2)}x` : `${c.value > 0 ? "+" : ""}${fmtNumber(c.value, prefs.numberStyle, 1)}%`}
                        </p>
                        <ProvenanceBadge value={c.provenance} />
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </section>
            <section className="rounded-md border border-rule bg-panel p-5">
              <RevenueChart observations={v.observations} numberStyle={prefs.numberStyle} />
            </section>
          </div>
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <section className="rounded-md border border-rule bg-panel p-5">
          <h3 className="text-[16px] font-semibold">Sources available on this date</h3>
          <ul className="mt-2 divide-y divide-rule text-sm">
            {v.sources.map((s) => (
              <li key={s.id} className="py-2.5">
                <a href={s.url} target="_blank" rel="noopener noreferrer" className="font-medium underline decoration-rule-strong underline-offset-2 hover:decoration-ink">
                  {s.title}
                </a>
                <p className="text-ink-3">
                  {s.publisher}. {TIER_LABEL[s.tier]} (tier {s.tier}), published <span className="num">{fmtDate(s.published_on)}</span>.
                </p>
                {s.notes && <p className="text-ink-3">{s.notes}</p>}
              </li>
            ))}
          </ul>
        </section>
        <section className="rounded-md border border-rule bg-panel p-5">
          <h3 className="text-[16px] font-semibold">Known gaps</h3>
          <p className="text-sm text-ink-3">Inputs that are missing, and why. Later modules must work around these, not fill them in.</p>
          <ul className="mt-2 list-disc space-y-1.5 pl-5 text-sm text-ink-2 marker:text-ink-3">
            {v.limitations.map((l) => <li key={l}>{l}</li>)}
          </ul>
        </section>
      </div>
    </div>
  );
}

export default function OverviewPage() {
  const deals = useApi<DealSummary[]>("/api/v1/deals");
  if (deals.status === "loading") return <Loading label="Connecting to DEALIQ" />;
  if (deals.status === "error") return <ErrorState message={deals.error} onRetry={deals.retry} />;
  if (deals.data.length === 0)
    return <Empty title="No deals loaded yet">Add a sourced deal file to backend/app/data/ or seed the database.</Empty>;
  return <DealWorkspace dealId={deals.data[0].id} />;
}
