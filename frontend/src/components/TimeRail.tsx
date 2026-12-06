"use client";

import { useEffect, useId, useState } from "react";
import type { DealEvent } from "@/lib/api";
import { fmtDate } from "@/lib/format";

const DAY = 86_400_000;
const toDay = (iso: string) => Math.round(new Date(`${iso}T00:00:00Z`).getTime() / DAY);
const fromDay = (d: number) => new Date(d * DAY).toISOString().slice(0, 10);

const EVENT_COLOR: Record<DealEvent["event_type"], string> = {
  announcement: "var(--accent)",
  completion: "var(--prov-verified)",
  tranche: "var(--prov-calculated)",
  update: "var(--ink-3)",
};

interface Props {
  announcedOn: string;
  today: string;
  asOf: string;
  events: DealEvent[];
  hiddenCount: number;
  onChange: (asOf: string) => void;
}

/**
 * The point-in-time control. Only events public on or before `asOf` are drawn;
 * everything to the right of the marker is hatched out, because in the
 * deal-date view the future must not be visible, not even as a marker.
 */
export function TimeRail({ announcedOn, today, asOf, events, hiddenCount, onChange }: Props) {
  const start = toDay(announcedOn) - 60;
  const end = toDay(today);
  const span = end - start;
  const pct = (iso: string) => ((toDay(iso) - start) / span) * 100;

  // Slider moves locally and commits after a short pause, so dragging doesn't flood the API.
  const [draft, setDraft] = useState(toDay(asOf));
  useEffect(() => setDraft(toDay(asOf)), [asOf]);
  useEffect(() => {
    const iso = fromDay(draft);
    if (iso === asOf) return;
    const t = setTimeout(() => onChange(iso), 250);
    return () => clearTimeout(t);
  }, [draft, asOf, onChange]);

  const draftIso = fromDay(draft);
  const markerPct = ((draft - start) / span) * 100;
  const years: number[] = [];
  for (let y = new Date(announcedOn).getUTCFullYear() + 1; y <= new Date(today).getUTCFullYear(); y++) years.push(y);
  const sliderId = useId();
  const isDealDate = draftIso === announcedOn;

  return (
    <section aria-labelledby={`${sliderId}-h`} className="rounded-md border border-rule bg-panel p-5">
      <div className="flex flex-wrap items-baseline justify-between gap-3">
        <div>
          <h2 id={`${sliderId}-h`} className="text-[19px] font-semibold">
            {isDealDate ? "What an analyst could know on the announcement date" : `What was public on ${fmtDate(draftIso)}`}
          </h2>
          <p className="mt-0.5 text-sm text-ink-2">
            Move the marker to change the information date. Figures, events and sources published later are withheld.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <button
            onClick={() => onChange(announcedOn)}
            aria-pressed={isDealDate}
            className={`rounded border px-2.5 py-1 ${isDealDate ? "border-accent bg-accent text-accent-ink" : "border-rule-strong hover:bg-panel-sunk"}`}
          >
            Deal date
          </button>
          <button
            onClick={() => onChange(today)}
            aria-pressed={draftIso === today}
            className={`rounded border px-2.5 py-1 ${draftIso === today ? "border-accent bg-accent text-accent-ink" : "border-rule-strong hover:bg-panel-sunk"}`}
          >
            Today
          </button>
          <label className="inline-flex items-center gap-1.5 text-ink-2">
            <span className="sr-only">Information date</span>
            <input
              type="date"
              value={draftIso}
              min={fromDay(start)}
              max={today}
              onChange={(e) => e.target.value && onChange(e.target.value)}
              className="num rounded border border-rule-strong bg-panel px-2 py-0.5 text-ink"
            />
          </label>
        </div>
      </div>

      <div className="relative mt-8 mb-2 h-16 select-none">
        {/* track */}
        <div className="absolute inset-x-0 top-6 h-[3px] rounded bg-rule" />
        <div className="absolute left-0 top-6 h-[3px] rounded bg-ink-2" style={{ width: `${markerPct}%` }} />
        {/* withheld future */}
        <div
          aria-hidden
          className="absolute top-2 bottom-3 right-0 rounded-sm"
          style={{
            left: `${markerPct}%`,
            background:
              "repeating-linear-gradient(135deg, transparent 0 6px, color-mix(in srgb, var(--ink-3) 18%, transparent) 6px 7px)",
          }}
        />
        {/* year ticks */}
        {years.map((y) => {
          const p = pct(`${y}-01-01`);
          return (
            <div key={y} className="absolute top-8 -translate-x-1/2 text-[12px] text-ink-3" style={{ left: `${p}%` }}>
              <div className="mx-auto mb-1 h-2 w-px bg-rule-strong" />
              <span className="num">{y}</span>
            </div>
          );
        })}
        {/* visible events */}
        {events.map((e) => (
          <div
            key={e.id}
            className="absolute top-[19px] h-[17px] w-[17px] -translate-x-1/2 rounded-full border-[3px] bg-panel"
            style={{ left: `${pct(e.event_date)}%`, borderColor: EVENT_COLOR[e.event_type] }}
            title={`${fmtDate(e.event_date)} — ${e.title}`}
          />
        ))}
        {/* as-of marker */}
        <div className="pointer-events-none absolute top-0 bottom-3 w-[2px] -translate-x-1/2 bg-accent" style={{ left: `${markerPct}%` }}>
          <span
            className={`num absolute -top-6 whitespace-nowrap ${markerPct > 92 ? "right-0" : markerPct < 8 ? "left-0" : "left-1/2 -translate-x-1/2"}`}
          >
            <span className="rounded bg-accent px-1.5 py-0.5 text-[12px] font-medium text-accent-ink">{fmtDate(draftIso)}</span>
          </span>
        </div>
        <label htmlFor={sliderId} className="sr-only">Information date</label>
        <input
          id={sliderId}
          type="range"
          min={start}
          max={end}
          value={draft}
          onChange={(e) => setDraft(Number(e.target.value))}
          aria-valuetext={fmtDate(draftIso)}
          className="absolute inset-0 h-full w-full cursor-ew-resize opacity-0"
        />
      </div>

      <div className="flex flex-wrap items-start justify-between gap-4 border-t border-rule pt-3 text-sm">
        <ol className="space-y-1.5">
          {events.map((e) => (
            <li key={e.id} className="flex gap-3">
              <span className="num w-24 shrink-0 text-ink-3">{fmtDate(e.event_date)}</span>
              <span className="mt-1.5 h-2 w-2 shrink-0 rounded-full" style={{ background: EVENT_COLOR[e.event_type] }} />
              <span>
                <span className="font-medium">{e.title}.</span> <span className="text-ink-2">{e.detail}</span>
              </span>
            </li>
          ))}
        </ol>
        <p className="num text-ink-3">
          {hiddenCount === 0 ? "Nothing withheld" : `${hiddenCount} later ${hiddenCount === 1 ? "item" : "items"} withheld`}
        </p>
      </div>
    </section>
  );
}
