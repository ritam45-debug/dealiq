import { AlertCircle, Check, MinusCircle } from "lucide-react";
import type { AgentTraceEntry } from "@/lib/api";

const AGENT_LABEL: Record<string, string> = {
  origination: "Origination",
  research: "Research",
  company_intelligence: "Company Intelligence",
  financial_analyst: "Financial Analyst",
  valuation: "Valuation",
  synergy: "Synergy",
  risk: "Risk",
  structuring: "Structuring",
  devils_advocate: "Devil's Advocate",
  investment_committee: "Investment Committee",
};

function StatusIcon({ status }: { status: AgentTraceEntry["status"] }) {
  if (status === "ok") return <Check className="h-4 w-4 text-ok" aria-hidden />;
  if (status === "error") return <AlertCircle className="h-4 w-4 text-danger" aria-hidden />;
  return <MinusCircle className="h-4 w-4 text-ink-3" aria-hidden />;
}

const STATUS_LABEL: Record<AgentTraceEntry["status"], string> = {
  ok: "Ran",
  error: "Failed",
  not_implemented: "Not run",
};

export function AgentTrace({ trace }: { trace: AgentTraceEntry[] }) {
  return (
    <details className="rounded-md border border-rule bg-panel-sunk p-3 text-[13px]">
      <summary className="cursor-pointer select-none font-medium text-ink-2">
        Agent run trace ({trace.filter((t) => t.status === "ok").length}/{trace.length} ran)
      </summary>
      <ul className="mt-2 space-y-1.5">
        {trace.map((t) => (
          <li key={t.agent} className="flex items-start gap-2">
            <StatusIcon status={t.status} />
            <div>
              <span className="font-medium text-ink">{AGENT_LABEL[t.agent] ?? t.agent}</span>
              <span className="ml-1.5 text-ink-3">— {STATUS_LABEL[t.status]}</span>
              {t.detail && <p className="text-ink-3">{t.detail}</p>}
            </div>
          </li>
        ))}
      </ul>
    </details>
  );
}
