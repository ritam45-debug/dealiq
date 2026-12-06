// Original DEALIQ mark: two offset bars converging into one — two entities, one deal.
export function Logo({ className = "" }: { className?: string }) {
  return (
    <span className={`inline-flex items-center gap-2 ${className}`}>
      <svg viewBox="0 0 24 24" width="22" height="22" aria-hidden>
        <rect x="2" y="4" width="11" height="5" rx="1" fill="var(--ink)" />
        <rect x="2" y="15" width="11" height="5" rx="1" fill="var(--ink)" opacity="0.55" />
        <path d="M13 6.5 L20 12 L13 17.5" fill="none" stroke="var(--accent)" strokeWidth="2.4" strokeLinejoin="round" />
      </svg>
      <span className="font-cond text-[19px] font-semibold tracking-tight text-ink">
        DEAL<span className="text-ink-3">IQ</span>
      </span>
    </span>
  );
}
