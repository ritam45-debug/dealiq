import type { ProvenanceClass } from "@/lib/api";

const META: Record<ProvenanceClass, { label: string; color: string; meaning: string }> = {
  VERIFIED: { label: "Verified", color: "var(--prov-verified)", meaning: "Directly reported in an official filing or company disclosure" },
  REPORTED: { label: "Reported", color: "var(--prov-reported)", meaning: "Reported by a secondary source; not yet matched to an official filing" },
  CALCULATED: { label: "Calculated", color: "var(--prov-calculated)", meaning: "Computed by DEALIQ's deterministic engine from stored figures" },
  ESTIMATED: { label: "Estimated", color: "var(--prov-estimated)", meaning: "Produced from documented, editable assumptions" },
  AI_GENERATED: { label: "AI-generated", color: "var(--prov-ai)", meaning: "Interpretation or recommendation written by an AI agent" },
};

export const PROVENANCE_ORDER: ProvenanceClass[] = ["VERIFIED", "REPORTED", "CALCULATED", "ESTIMATED", "AI_GENERATED"];

export function provenanceMeta(p: ProvenanceClass) {
  return META[p];
}

export function ProvenanceBadge({ value }: { value: ProvenanceClass }) {
  const m = META[value];
  return (
    <span
      title={m.meaning}
      className="inline-flex items-center gap-1.5 whitespace-nowrap rounded-[3px] border px-1.5 py-px text-[12px] font-medium"
      style={{ color: m.color, borderColor: `color-mix(in srgb, ${m.color} 45%, transparent)` }}
    >
      <span aria-hidden className="h-1.5 w-1.5 rounded-full" style={{ background: m.color }} />
      {m.label}
    </span>
  );
}
