"use client";

import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { Observation } from "@/lib/api";
import { fmtNumber, type NumberStyle } from "@/lib/format";

interface Row {
  period: string;
  range: [number, number];
  kind: "reported" | "estimate";
}

/**
 * Reported revenue as solid bars; a company-disclosed estimate range as an
 * outlined floating bar (low → high). No midpoint is invented.
 */
export function RevenueChart({ observations, numberStyle }: { observations: Observation[]; numberStyle: NumberStyle }) {
  const reported = observations
    .filter((o) => o.metric === "revenue_from_operations" && o.period_end)
    .sort((a, b) => a.period_end!.localeCompare(b.period_end!));
  const low = observations.find((o) => o.metric === "turnover_company_estimate_low");
  const high = observations.find((o) => o.metric === "turnover_company_estimate_high");

  const rows: Row[] = reported.map((o) => ({ period: o.period.replace("FY20", "FY"), range: [0, o.value], kind: "reported" }));
  if (low && high) rows.push({ period: low.period.replace("FY20", "FY"), range: [low.value, high.value], kind: "estimate" });
  if (rows.length === 0) return null;

  const unitLabel = numberStyle === "indian" ? "₹ crore" : "₹ crore (1 cr = 10 mn)";

  return (
    <figure>
      <figcaption className="mb-2 flex items-baseline justify-between text-sm">
        <span className="font-medium">Capital Foods revenue from operations</span>
        <span className="text-ink-3">{unitLabel}</span>
      </figcaption>
      <div className="h-52">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={rows} margin={{ top: 8, right: 4, bottom: 0, left: -8 }} barCategoryGap="28%">
            <CartesianGrid vertical={false} stroke="var(--rule)" />
            <XAxis dataKey="period" tickLine={false} axisLine={{ stroke: "var(--rule-strong)" }} tick={{ fill: "var(--ink-2)", fontSize: 12 }} />
            <YAxis tickLine={false} axisLine={false} tick={{ fill: "var(--ink-3)", fontSize: 12 }} tickFormatter={(v) => fmtNumber(v, numberStyle, 0)} />
            <Tooltip
              cursor={{ fill: "var(--panel-sunk)" }}
              contentStyle={{ background: "var(--panel)", border: "1px solid var(--rule-strong)", borderRadius: 4, color: "var(--ink)", fontSize: 13 }}
              formatter={(_v, _n, item) => {
                const r = item.payload as Row;
                return r.kind === "estimate"
                  ? [`${fmtNumber(r.range[0], numberStyle)}–${fmtNumber(r.range[1], numberStyle)} cr`, "Company estimate"]
                  : [`${fmtNumber(r.range[1], numberStyle)} cr`, "Reported"];
              }}
            />
            <Bar dataKey="range" radius={[2, 2, 0, 0]} isAnimationActive={false}>
              {rows.map((r) => (
                <Cell
                  key={r.period}
                  fill={r.kind === "reported" ? "var(--prov-verified)" : "transparent"}
                  stroke={r.kind === "estimate" ? "var(--prov-verified)" : undefined}
                  strokeDasharray={r.kind === "estimate" ? "4 3" : undefined}
                  strokeWidth={r.kind === "estimate" ? 1.5 : 0}
                />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
      <p className="mt-2 text-[13px] text-ink-3">
        Solid: reported. Dashed: range disclosed by the company for FY24, not an actual result. Basis (standalone or consolidated) not stated in the source.
      </p>
    </figure>
  );
}
