import type { Observation } from "./api";

export type NumberStyle = "indian" | "international";

const DATE_FMT = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric" });

export function fmtDate(iso: string): string {
  return DATE_FMT.format(new Date(`${iso}T00:00:00`));
}

export function fmtNumber(value: number, style: NumberStyle, maxFrac = 2): string {
  return new Intl.NumberFormat(style === "indian" ? "en-IN" : "en-US", {
    maximumFractionDigits: maxFrac,
  }).format(value);
}

/** Render an observation value with its unit and currency, never dropping either. */
export function fmtObservation(o: Pick<Observation, "value" | "unit" | "currency">, style: NumberStyle): string {
  switch (o.unit) {
    case "percent":
      return `${fmtNumber(o.value, style, 2)}%`;
    case "x":
      return `${fmtNumber(o.value, style, 2)}x`;
    case "shares":
      return `${fmtNumber(o.value, style, 0)} shares`;
    case "crore": {
      const symbol = o.currency === "INR" ? "₹" : o.currency ? `${o.currency} ` : "";
      if (style === "international") {
        // 1 crore = 10 million
        return `${symbol}${fmtNumber(o.value * 10, style, 1)} mn`;
      }
      return `${symbol}${fmtNumber(o.value, style, 1)} cr`;
    }
    default:
      return `${fmtNumber(o.value, style)} ${o.unit}`;
  }
}

export const TIER_LABEL: Record<number, string> = {
  1: "Regulatory filing",
  2: "Company disclosure",
  3: "Financial database",
  4: "Secondary source",
};
