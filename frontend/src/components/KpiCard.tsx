import type { ReactNode } from "react";

interface KpiCardProps {
  title: string;
  value: string | number;
  subtitle?: string;
  accent?: "indigo" | "emerald" | "amber" | "rose" | "sky";
  icon?: ReactNode;
}

const ACCENT_RING: Record<NonNullable<KpiCardProps["accent"]>, string> = {
  indigo: "border-indigo-500/30 bg-indigo-500/5",
  emerald: "border-emerald-500/30 bg-emerald-500/5",
  amber: "border-amber-500/30 bg-amber-500/5",
  rose: "border-rose-500/30 bg-rose-500/5",
  sky: "border-sky-500/30 bg-sky-500/5",
};

export function KpiCard({
  title,
  value,
  subtitle,
  accent = "indigo",
  icon,
}: KpiCardProps) {
  return (
    <div
      className={`rounded-xl border border-slate-800 bg-slate-900/70 p-4 shadow-sm transition-colors hover:border-slate-700 ${ACCENT_RING[accent]}`}
    >
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-medium uppercase tracking-wider text-slate-400">
          {title}
        </span>
        {icon && <span className="text-slate-400">{icon}</span>}
      </div>
      <div className="mt-2 text-2xl font-semibold tracking-tight text-slate-100">
        {value}
      </div>
      {subtitle && <div className="mt-1 text-xs text-slate-400">{subtitle}</div>}
    </div>
  );
}
