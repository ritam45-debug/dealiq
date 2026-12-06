"use client";

import { usePreferences, type Theme } from "@/lib/preferences";
import type { NumberStyle } from "@/lib/format";
import { fmtObservation } from "@/lib/format";

const ACCENTS = [
  { name: "Indigo", value: "#2f4ba8" },
  { name: "Teal", value: "#0f6f73" },
  { name: "Oxblood", value: "#8a2432" },
  { name: "Slate", value: "#475569" },
  { name: "Ochre", value: "#9a6a12" },
];

function Segmented<T extends string>({ label, value, options, onChange }: { label: string; value: T; options: { value: T; label: string }[]; onChange: (v: T) => void }) {
  return (
    <fieldset>
      <legend className="mb-2 font-medium">{label}</legend>
      <div className="inline-flex rounded border border-rule-strong p-0.5">
        {options.map((o) => (
          <label key={o.value} className={`cursor-pointer rounded px-3 py-1 text-sm ${value === o.value ? "bg-accent text-accent-ink" : "text-ink-2 hover:text-ink"}`}>
            <input type="radio" className="sr-only" name={label} checked={value === o.value} onChange={() => onChange(o.value)} />
            {o.label}
          </label>
        ))}
      </div>
    </fieldset>
  );
}

export default function SettingsPage() {
  const { prefs, update } = usePreferences();
  const sample = { value: 5100, unit: "crore", currency: "INR" as const };

  return (
    <div className="max-w-2xl space-y-6">
      <header>
        <h1 className="text-[34px] font-semibold">Settings</h1>
        <p className="mt-2 text-ink-2">Display preferences are saved in this browser.</p>
      </header>

      <section className="space-y-6 rounded-md border border-rule bg-panel p-5">
        <Segmented<Theme>
          label="Theme"
          value={prefs.theme}
          options={[{ value: "light", label: "Light" }, { value: "dark", label: "Dark" }]}
          onChange={(theme) => update({ theme })}
        />

        <fieldset>
          <legend className="mb-2 font-medium">Accent colour</legend>
          <div className="flex flex-wrap items-center gap-2">
            <button
              onClick={() => update({ accent: null })}
              aria-pressed={prefs.accent === null}
              className={`rounded border px-2.5 py-1 text-sm ${prefs.accent === null ? "border-accent" : "border-rule-strong"}`}
            >
              Theme default
            </button>
            {ACCENTS.map((a) => (
              <button
                key={a.value}
                onClick={() => update({ accent: a.value })}
                aria-pressed={prefs.accent === a.value}
                aria-label={a.name}
                title={a.name}
                className={`h-7 w-7 rounded-full border-2 ${prefs.accent === a.value ? "border-ink" : "border-transparent"}`}
                style={{ background: a.value }}
              />
            ))}
            <label className="ml-2 inline-flex items-center gap-2 text-sm text-ink-2">
              Custom
              <input
                type="color"
                value={prefs.accent ?? "#2f4ba8"}
                onChange={(e) => update({ accent: e.target.value })}
                className="h-7 w-10 cursor-pointer rounded border border-rule-strong bg-panel"
              />
            </label>
          </div>
          <p className="mt-2 text-sm text-ink-3">Text on the accent switches between dark and light automatically to stay readable.</p>
        </fieldset>

        <div>
          <Segmented<NumberStyle>
            label="Number format"
            value={prefs.numberStyle}
            options={[{ value: "indian", label: "Indian (crore)" }, { value: "international", label: "International (million)" }]}
            onChange={(numberStyle) => update({ numberStyle })}
          />
          <p className="num mt-2 text-sm text-ink-3">Example: {fmtObservation(sample, prefs.numberStyle)}</p>
        </div>
      </section>
    </div>
  );
}
