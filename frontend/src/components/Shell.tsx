"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState, type ReactNode } from "react";
import { Menu, Moon, Sun, X } from "lucide-react";
import type { Health, ModuleInfo, ModuleStatus } from "@/lib/api";
import { NAV_BOTTOM, NAV_MODULES, NAV_TOP, type NavItem } from "@/lib/nav";
import { usePreferences } from "@/lib/preferences";
import { useApi } from "@/lib/useApi";
import { Logo } from "./Logo";

const STATUS_DOT: Record<ModuleStatus, string> = {
  live: "var(--ok)",
  foundation: "var(--warn)",
  planned: "var(--rule-strong)",
};
const STATUS_TEXT: Record<ModuleStatus, string> = { live: "Live", foundation: "Partly built", planned: "Planned" };

function NavLink({ item, status, onNavigate }: { item: NavItem; status?: ModuleStatus; onNavigate: () => void }) {
  const path = usePathname();
  const active = item.href === "/" ? path === "/" : path.startsWith(item.href);
  const Icon = item.icon;
  return (
    <Link
      href={item.href}
      onClick={onNavigate}
      aria-current={active ? "page" : undefined}
      className={`group flex items-center gap-2.5 rounded px-2.5 py-[7px] text-[14px] ${
        active ? "bg-accent text-accent-ink" : "text-ink-2 hover:bg-panel-sunk hover:text-ink"
      }`}
    >
      {item.number ? (
        <span className={`num w-4 text-right text-[12px] ${active ? "opacity-80" : "text-ink-3"}`}>{item.number}</span>
      ) : (
        <Icon className="h-4 w-4 shrink-0" aria-hidden />
      )}
      <span className="flex-1 truncate">{item.label}</span>
      {status && status !== "live" && (
        <span
          title={STATUS_TEXT[status]}
          aria-label={STATUS_TEXT[status]}
          className="h-1.5 w-1.5 rounded-full"
          style={{ background: active ? "currentColor" : STATUS_DOT[status] }}
        />
      )}
    </Link>
  );
}

function HealthPill() {
  const h = useApi<Health>("/api/v1/health");
  if (h.status === "loading") return <span className="text-sm text-ink-3">Checking API…</span>;
  if (h.status === "error")
    return (
      <span className="inline-flex items-center gap-1.5 text-sm text-danger" title={h.error}>
        <span className="h-2 w-2 rounded-full bg-danger" /> API offline
      </span>
    );
  const db = h.data.components.database.status;
  return (
    <span
      className="hidden items-center gap-3 text-sm text-ink-2 md:inline-flex"
      title={`Environment: ${h.data.environment} · API v${h.data.version}`}
    >
      <span className="inline-flex items-center gap-1.5">
        <span className="h-2 w-2 rounded-full bg-ok" /> API
      </span>
      <span className="inline-flex items-center gap-1.5">
        <span className={`h-2 w-2 rounded-full ${db === "connected" ? "bg-ok" : db === "error" ? "bg-danger" : "bg-rule-strong"}`} />
        {db === "connected" ? "Database" : db === "error" ? "Database error" : "Seed data (no database)"}
      </span>
      <span className="inline-flex items-center gap-1.5">
        <span className={`h-2 w-2 rounded-full ${h.data.components.llm === "configured" ? "bg-ok" : "bg-rule-strong"}`} />
        {h.data.components.llm === "configured" ? "AI agents" : "AI not connected"}
      </span>
    </span>
  );
}

export function Shell({ children }: { children: ReactNode }) {
  const modules = useApi<ModuleInfo[]>("/api/v1/modules");
  const { prefs, update } = usePreferences();
  const [open, setOpen] = useState(false);
  const statusOf = (id: string) => modules.data?.find((m) => m.id === id)?.status;
  const close = () => setOpen(false);

  const nav = (
    <nav aria-label="Main" className="flex h-full flex-col gap-5 overflow-y-auto px-3 py-4">
      <div className="px-2.5 pb-1">
        <Logo />
        <p className="mt-1 text-[12px] text-ink-3">Intelligence Behind Every Deal.</p>
      </div>
      <div className="space-y-0.5">{NAV_TOP.map((i) => <NavLink key={i.id} item={i} onNavigate={close} />)}</div>
      <div>
        <p className="px-2.5 pb-1.5 text-[12px] font-medium text-ink-3">Deal workflow</p>
        <div className="space-y-0.5">
          {NAV_MODULES.map((i) => <NavLink key={i.id} item={i} status={statusOf(i.id)} onNavigate={close} />)}
        </div>
      </div>
      <div className="mt-auto space-y-0.5 border-t border-rule pt-3">
        {NAV_BOTTOM.map((i) => <NavLink key={i.id} item={i} onNavigate={close} />)}
      </div>
    </nav>
  );

  return (
    <div className="flex min-h-screen">
      <aside className="sticky top-0 hidden h-screen w-60 shrink-0 border-r border-rule bg-panel lg:block">{nav}</aside>

      {open && (
        <div className="fixed inset-0 z-40 lg:hidden" role="dialog" aria-modal="true" aria-label="Navigation">
          <button aria-label="Close navigation" className="absolute inset-0 bg-ink/30" onClick={close} />
          <aside className="relative h-full w-64 border-r border-rule bg-panel">{nav}</aside>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-12 items-center gap-3 border-b border-rule bg-panel/95 px-4 backdrop-blur lg:px-6">
          <button
            className="rounded p-1.5 text-ink-2 hover:bg-panel-sunk lg:hidden"
            onClick={() => setOpen((o) => !o)}
            aria-label={open ? "Close navigation" : "Open navigation"}
          >
            {open ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>
          <span className="lg:hidden"><Logo /></span>
          <div className="ml-auto flex items-center gap-4">
            <HealthPill />
            <button
              onClick={() => update({ theme: prefs.theme === "dark" ? "light" : "dark" })}
              className="rounded p-1.5 text-ink-2 hover:bg-panel-sunk hover:text-ink"
              aria-label={prefs.theme === "dark" ? "Switch to light theme" : "Switch to dark theme"}
            >
              {prefs.theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
          </div>
        </header>
        <main className="flex-1 px-4 py-6 lg:px-8 lg:py-8">{children}</main>
      </div>
    </div>
  );
}
