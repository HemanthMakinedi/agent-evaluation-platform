import { useCallback, useEffect, useState } from "react";
import { Activity, AlertTriangle, CheckCircle2, Cpu, Gauge } from "lucide-react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { apiClient } from "../api/client";
import { EmptyState, ErrorBanner, LoadingSkeleton } from "../components/FeedbackStates";
import { KpiCard } from "../components/KpiCard";
import type { LeaderboardEntry, OverviewMetricsResponse } from "../types/api";

export function OverviewPage() {
  const [overview, setOverview] = useState<OverviewMetricsResponse | null>(null);
  const [leaderboard, setLeaderboard] = useState<LeaderboardEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [ov, lb] = await Promise.all([
        apiClient.getOverviewMetrics(),
        apiClient.getLeaderboard(),
      ]);
      setOverview(ov);
      setLeaderboard(lb);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load overview metrics.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  if (loading) return <LoadingSkeleton rows={6} />;
  if (error) return <ErrorBanner message={error} onRetry={() => void loadData()} />;
  if (!overview) {
    return (
      <EmptyState
        title="No overview telemetry available"
        description="Submit agent runs or run a benchmark to populate platform metrics."
      />
    );
  }

  const trendData = overview.evaluation_trends.map((item) => ({
    date: item.date,
    avgScorePercent:
      item.average_score !== null ? Number((item.average_score * 100).toFixed(1)) : 0,
    passRate: Number(item.pass_rate_percent.toFixed(1)),
    hallucinations: item.hallucination_count,
  }));

  const agentPerfData = leaderboard.slice(0, 8).map((entry) => ({
    agent: `${entry.agent_name}:${entry.agent_version}`,
    avgScore: Number((entry.average_score * 100).toFixed(1)),
    toolAccuracy: Number(entry.tool_selection_accuracy_percent.toFixed(1)),
    hallucinationRate: Number(entry.hallucination_rate_percent.toFixed(1)),
  }));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-xl font-semibold text-slate-100">Overview Dashboard</h1>
          <p className="text-xs text-slate-400">
            Real-time agent execution quality, evaluation health, and reliability telemetry
          </p>
        </div>
        <button
          type="button"
          onClick={() => void loadData()}
          className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-800"
        >
          Refresh
        </button>
      </div>

      {/* Primary KPI Row */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
        <KpiCard
          title="Total Evaluations"
          value={overview.evaluation_count}
          subtitle={`${overview.total_runs} runs · ${overview.evaluator_latency.length} evaluators`}
          accent="indigo"
          icon={<Activity className="h-4 w-4" />}
        />
        <KpiCard
          title="Average Score"
          value={
            overview.average_score !== null
              ? `${(overview.average_score * 100).toFixed(1)}%`
              : "N/A"
          }
          subtitle={`Pass rate: ${overview.pass_rate_percent.toFixed(1)}%`}
          accent="emerald"
          icon={<Gauge className="h-4 w-4" />}
        />
        <KpiCard
          title="Hallucination Rate"
          value={`${overview.hallucination_rate_percent.toFixed(1)}%`}
          subtitle={`${overview.failed_evaluations} failed metrics`}
          accent="rose"
          icon={<AlertTriangle className="h-4 w-4" />}
        />
        <KpiCard
          title="Tool Accuracy"
          value={`${overview.tool_accuracy_percent.toFixed(1)}%`}
          subtitle={`Avg run latency: ${overview.average_run_latency_ms.toFixed(0)} ms`}
          accent="amber"
          icon={<Cpu className="h-4 w-4" />}
        />
        <KpiCard
          title="Completion Rate"
          value={`${overview.completion_rate_percent.toFixed(1)}%`}
          subtitle={`${overview.completed_runs} completed / ${overview.failed_runs} failed`}
          accent="sky"
          icon={<CheckCircle2 className="h-4 w-4" />}
        />
      </div>

      {/* Charts */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <h2 className="text-sm font-semibold text-slate-100">Evaluation Trends</h2>
          <p className="mb-3 text-xs text-slate-400">
            Daily weighted score (%) and pass rate (%)
          </p>
          {trendData.length === 0 ? (
            <EmptyState
              title="No trend history yet"
              description="Evaluation trend buckets appear after runs complete."
            />
          ) : (
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={trendData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="date" stroke="#94a3b8" fontSize={11} />
                  <YAxis domain={[0, 100]} stroke="#94a3b8" fontSize={11} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#0f172a",
                      borderColor: "#334155",
                      borderRadius: "8px",
                      fontSize: "12px",
                    }}
                  />
                  <Legend wrapperStyle={{ fontSize: "12px" }} />
                  <Area
                    type="monotone"
                    dataKey="avgScorePercent"
                    name="Avg Score %"
                    stroke="#6366f1"
                    fill="#6366f1"
                    fillOpacity={0.2}
                  />
                  <Area
                    type="monotone"
                    dataKey="passRate"
                    name="Pass Rate %"
                    stroke="#10b981"
                    fill="#10b981"
                    fillOpacity={0.15}
                  />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <h2 className="text-sm font-semibold text-slate-100">
            Agent Performance Trends
          </h2>
          <p className="mb-3 text-xs text-slate-400">
            Average score (%) vs tool accuracy (%) across agent versions
          </p>
          {agentPerfData.length === 0 ? (
            <EmptyState
              title="No agents evaluated yet"
              description="Register an agent version and submit runs to compare performance."
            />
          ) : (
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={agentPerfData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="agent" stroke="#94a3b8" fontSize={11} />
                  <YAxis domain={[0, 100]} stroke="#94a3b8" fontSize={11} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#0f172a",
                      borderColor: "#334155",
                      borderRadius: "8px",
                      fontSize: "12px",
                    }}
                  />
                  <Legend wrapperStyle={{ fontSize: "12px" }} />
                  <Bar dataKey="avgScore" name="Score %" fill="#6366f1" radius={[4, 4, 0, 0]} />
                  <Bar
                    dataKey="toolAccuracy"
                    name="Tool Accuracy %"
                    fill="#10b981"
                    radius={[4, 4, 0, 0]}
                  />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      </div>

      {/* Automated vs Human Review + Evaluator Observability Summary */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <h2 className="text-sm font-semibold text-slate-100">
            Evaluator Latency & Reliability
          </h2>
          <div className="mt-3 overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-800 text-slate-400">
                  <th className="py-2 pr-3 font-medium">Evaluator</th>
                  <th className="py-2 pr-3 font-medium">Count</th>
                  <th className="py-2 pr-3 font-medium">Avg Latency</th>
                  <th className="py-2 pr-3 font-medium">Failures</th>
                  <th className="py-2 font-medium">Timeouts</th>
                </tr>
              </thead>
              <tbody>
                {overview.evaluator_latency.map((row) => (
                  <tr key={row.evaluator_type} className="border-b border-slate-800/60">
                    <td className="py-2 pr-3 font-mono text-slate-200">{row.evaluator_type}</td>
                    <td className="py-2 pr-3 text-slate-300">{row.evaluation_count}</td>
                    <td className="py-2 pr-3 text-slate-300">{row.avg_latency_ms.toFixed(2)} ms</td>
                    <td className="py-2 pr-3 text-rose-300">{row.failures}</td>
                    <td className="py-2 text-amber-300">{row.timeouts}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <h2 className="text-sm font-semibold text-slate-100">
            Automated vs Human Review Coverage
          </h2>
          <div className="mt-3 grid grid-cols-2 gap-3 text-xs sm:grid-cols-3">
            <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
              <div className="text-slate-400">Automated Checks</div>
              <div className="mt-1 text-lg font-semibold text-slate-100">
                {overview.automated_reviews}
              </div>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
              <div className="text-slate-400">Human Reviews</div>
              <div className="mt-1 text-lg font-semibold text-slate-100">
                {overview.human_reviews.total}
              </div>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
              <div className="text-slate-400">Human Agreement</div>
              <div className="mt-1 text-lg font-semibold text-emerald-300">
                {overview.human_reviews.agreement_rate_percent !== null
                  ? `${overview.human_reviews.agreement_rate_percent.toFixed(1)}%`
                  : "N/A"}
              </div>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
              <div className="text-slate-400">Correct</div>
              <div className="mt-1 text-base font-semibold text-emerald-300">
                {overview.human_reviews.correct}
              </div>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
              <div className="text-slate-400">Incorrect / Override</div>
              <div className="mt-1 text-base font-semibold text-rose-300">
                {overview.human_reviews.incorrect} ({overview.human_reviews.overrides} overrides)
              </div>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
              <div className="text-slate-400">Needs Review</div>
              <div className="mt-1 text-base font-semibold text-amber-300">
                {overview.human_reviews.needs_review}
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
