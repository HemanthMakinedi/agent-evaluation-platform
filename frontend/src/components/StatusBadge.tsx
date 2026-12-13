interface StatusBadgeProps {
  value: string | null | undefined;
}

const STYLES: Record<string, string> = {
  pass: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
  completed: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
  success: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
  match: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
  correct: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
  improved: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
  retry_recovered: "bg-sky-500/15 text-sky-300 border-sky-500/30",
  running: "bg-sky-500/15 text-sky-300 border-sky-500/30",
  partial: "bg-amber-500/15 text-amber-300 border-amber-500/30",
  "partial match": "bg-amber-500/15 text-amber-300 border-amber-500/30",
  "needs review": "bg-amber-500/15 text-amber-300 border-amber-500/30",
  medium: "bg-amber-500/15 text-amber-300 border-amber-500/30",
  rate_limit: "bg-amber-500/15 text-amber-300 border-amber-500/30",
  timeout: "bg-amber-500/15 text-amber-300 border-amber-500/30",
  unchanged: "bg-slate-700/60 text-slate-300 border-slate-600",
  created: "bg-slate-700/60 text-slate-300 border-slate-600",
  low: "bg-slate-700/60 text-slate-300 border-slate-600",
  fail: "bg-rose-500/15 text-rose-300 border-rose-500/30",
  failed: "bg-rose-500/15 text-rose-300 border-rose-500/30",
  failure: "bg-rose-500/15 text-rose-300 border-rose-500/30",
  error: "bg-rose-500/15 text-rose-300 border-rose-500/30",
  mismatch: "bg-rose-500/15 text-rose-300 border-rose-500/30",
  incorrect: "bg-rose-500/15 text-rose-300 border-rose-500/30",
  regressed: "bg-rose-500/15 text-rose-300 border-rose-500/30",
  high: "bg-rose-500/15 text-rose-300 border-rose-500/30",
  critical: "bg-red-600/25 text-red-200 border-red-500/40",
};

export function StatusBadge({ value }: StatusBadgeProps) {
  const label = value ?? "—";
  const key = label.toLowerCase();
  const cls = STYLES[key] ?? "bg-slate-800 text-slate-300 border-slate-700";
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium ${cls}`}
    >
      {label}
    </span>
  );
}
