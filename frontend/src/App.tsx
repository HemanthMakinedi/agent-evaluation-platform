import { useEffect, useState } from "react";
import {
  BarChart3,
  Bot,
  FlaskConical,
  GitBranch,
  LayoutDashboard,
  ListChecks,
  Trophy,
} from "lucide-react";
import { apiClient } from "./api/client";
import { AnalyticsPage } from "./pages/AnalyticsPage";
import { BenchmarksPage } from "./pages/BenchmarksPage";
import { LeaderboardPage } from "./pages/LeaderboardPage";
import { OverviewPage } from "./pages/OverviewPage";
import { RunsPage } from "./pages/RunsPage";
import { TraceExplorerPage } from "./pages/TraceExplorerPage";

export type NavPageId =
  | "overview"
  | "runs"
  | "traces"
  | "analytics"
  | "benchmarks"
  | "leaderboard";

const NAV_ITEMS: Array<{
  id: NavPageId;
  label: string;
  icon: typeof LayoutDashboard;
}> = [
  { id: "overview", label: "Overview Dashboard", icon: LayoutDashboard },
  { id: "runs", label: "Agent Run Explorer", icon: ListChecks },
  { id: "traces", label: "Trace Explorer", icon: GitBranch },
  { id: "analytics", label: "Evaluation Analytics", icon: BarChart3 },
  { id: "benchmarks", label: "Benchmark Explorer", icon: FlaskConical },
  { id: "leaderboard", label: "Agent Leaderboard", icon: Trophy },
];

export default function App() {
  const [activePage, setActivePage] = useState<NavPageId>("overview");
  const [traceRunId, setTraceRunId] = useState<string | null>(null);
  const [apiReady, setApiReady] = useState<"checking" | "ready" | "degraded">("checking");

  useEffect(() => {
    let mounted = true;
    apiClient
      .getReadiness()
      .then((res) => {
        if (mounted) {
          setApiReady(res.status === "ready" ? "ready" : "degraded");
        }
      })
      .catch(() => {
        if (mounted) setApiReady("degraded");
      });
    return () => {
      mounted = false;
    };
  }, []);

  function handleOpenTrace(runId: string) {
    setTraceRunId(runId);
    setActivePage("traces");
  }

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col lg:flex-row">
      {/* Sidebar Navigation */}
      <aside className="w-full border-b border-slate-800 bg-slate-900/80 lg:w-64 lg:shrink-0 lg:border-b-0 lg:border-r">
        <div className="flex items-center justify-between border-b border-slate-800 px-5 py-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-600 text-white">
              <Bot className="h-4 w-4" />
            </div>
            <div>
              <div className="text-sm font-bold tracking-tight text-white">AgentEval Studio</div>
              <div className="text-[11px] text-slate-400">Agent Evaluation Platform</div>
            </div>
          </div>
        </div>

        <nav aria-label="Primary Navigation" className="p-3 space-y-1">
          {NAV_ITEMS.map(({ id, label, icon: Icon }) => {
            const active = activePage === id;
            return (
              <button
                key={id}
                type="button"
                onClick={() => setActivePage(id)}
                className={`flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-xs font-medium transition ${
                  active
                    ? "bg-indigo-600/20 text-indigo-300 border border-indigo-500/30"
                    : "text-slate-300 hover:bg-slate-800/70 hover:text-white border border-transparent"
                }`}
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span>{label}</span>
              </button>
            );
          })}
        </nav>

        <div className="px-5 py-3 border-t border-slate-800/80 text-[11px] text-slate-400">
          API Status:{" "}
          <span
            className={
              apiReady === "ready"
                ? "font-semibold text-emerald-400"
                : apiReady === "checking"
                ? "text-slate-300"
                : "font-semibold text-amber-400"
            }
          >
            {apiReady === "ready"
              ? "Ready"
              : apiReady === "checking"
              ? "Checking..."
              : "Offline / Mock"}
          </span>
        </div>
      </aside>

      {/* Main Content */}
      <main className="flex-1 overflow-x-hidden p-5 lg:p-8">
        <div className="mx-auto max-w-7xl">
          {activePage === "overview" && <OverviewPage />}
          {activePage === "runs" && <RunsPage onOpenTrace={handleOpenTrace} />}
          {activePage === "traces" && <TraceExplorerPage initialRunId={traceRunId} />}
          {activePage === "analytics" && <AnalyticsPage />}
          {activePage === "benchmarks" && <BenchmarksPage />}
          {activePage === "leaderboard" && <LeaderboardPage />}
        </div>
      </main>
    </div>
  );
}
