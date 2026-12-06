"use client";

import { notFound, useParams } from "next/navigation";
import { Check, Circle } from "lucide-react";
import type { ModuleInfo } from "@/lib/api";
import { MODULE_IDS, NAV_MODULES } from "@/lib/nav";
import { useApi } from "@/lib/useApi";
import { ErrorState, Loading } from "@/components/States";

const STATUS_COPY: Record<ModuleInfo["status"], string> = {
  live: "Live",
  foundation: "Partly built",
  planned: "Not built yet",
};

// Honest module page: shows exactly what works today and what is scheduled.
// Modules replace this page with their own workspace as each phase lands.
export default function ModulePage() {
  const { moduleId } = useParams<{ moduleId: string }>();
  if (!MODULE_IDS.includes(moduleId)) notFound();
  const nav = NAV_MODULES.find((m) => m.id === moduleId)!;
  const modules = useApi<ModuleInfo[]>("/api/v1/modules");

  if (modules.status === "loading") return <Loading label={`Loading ${nav.label}`} />;
  if (modules.status === "error") return <ErrorState message={modules.error} onRetry={modules.retry} />;
  const m = modules.data.find((x) => x.id === moduleId);
  if (!m) return <ErrorState message={`The API doesn't list a module called "${moduleId}". Check the backend module registry.`} />;
  const Icon = nav.icon;

  return (
    <div className="max-w-3xl space-y-6">
      <header>
        <p className="flex items-center gap-2 text-sm text-ink-2">
          <Icon className="h-4 w-4" aria-hidden /> Module {m.number} of 8
        </p>
        <h1 className="mt-1 text-[34px] font-semibold">{m.name}</h1>
        <p className="mt-2 max-w-[68ch] text-ink-2">{m.description}</p>
        <p className="mt-3 inline-flex items-center gap-2 rounded border border-rule-strong bg-panel px-2.5 py-1 text-sm">
          <span
            className="h-2 w-2 rounded-full"
            style={{ background: m.status === "live" ? "var(--ok)" : m.status === "foundation" ? "var(--warn)" : "var(--rule-strong)" }}
          />
          {STATUS_COPY[m.status]}, scheduled for build phase {m.phase}
        </p>
      </header>

      <section className="grid gap-4 sm:grid-cols-2">
        <div className="rounded-md border border-rule bg-panel p-5">
          <h2 className="text-[16px] font-semibold">Working now</h2>
          {m.capabilities_live.length === 0 ? (
            <p className="mt-2 text-sm text-ink-3">Nothing yet. This page will become the module workspace in phase {m.phase}.</p>
          ) : (
            <ul className="mt-2 space-y-1.5 text-sm">
              {m.capabilities_live.map((c) => (
                <li key={c} className="flex gap-2"><Check className="mt-0.5 h-4 w-4 shrink-0 text-ok" aria-hidden />{c}</li>
              ))}
            </ul>
          )}
        </div>
        <div className="rounded-md border border-rule bg-panel-sunk p-5">
          <h2 className="text-[16px] font-semibold">Coming in phase {m.phase}</h2>
          <ul className="mt-2 space-y-1.5 text-sm text-ink-2">
            {m.capabilities_planned.map((c) => (
              <li key={c} className="flex gap-2"><Circle className="mt-1 h-3 w-3 shrink-0 text-ink-3" aria-hidden />{c}</li>
            ))}
          </ul>
        </div>
      </section>
    </div>
  );
}
