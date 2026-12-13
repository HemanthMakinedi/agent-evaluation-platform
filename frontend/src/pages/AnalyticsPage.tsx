import { useCallback, useEffect, useState } from "react";
import { AlertTriangle, CheckSquare, Sliders, Wrench } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { apiClient } from "../api/client";
import { EmptyState, ErrorBanner, LoadingSkeleton } from "../components/FeedbackStates";
import { KpiCard } from "../components/KpiCard";
import { StatusBadge } from "../components/StatusBadge";
import type {
  EvaluationConfigItem,
  HallucinationMetricsResponse,
  HumanReviewItem,
  OverviewMetricsResponse,
  ToolMetricsResponse,
} from "../types/api";

type AnalyticsTab = "hallucinations" | "tools" | "reviews" | "configs";

export function AnalyticsPage() {
  const [tab, setTab] = useState<AnalyticsTab>("hallucinations");
  const [hallucinations, setHallucinations] = useState<HallucinationMetricsResponse | null>(null);
  const [tools, setTools] = useState<ToolMetricsResponse | null>(null);
  const [overview, setOverview] = useState<OverviewMetricsResponse | null>(null);
  const [reviews, setReviews] = useState<HumanReviewItem[]>([]);
  const [reviewFilter, setReviewFilter] = useState("");
  const [configs, setConfigs] = useState<EvaluationConfigItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadAnalytics = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [hallRes, toolRes, ovRes, revRes, cfgRes] = await Promise.all([
        apiClient.getHallucinationMetrics(),
        apiClient.getToolMetrics(),
        apiClient.getOverviewMetrics(),
        apiClient.listReviews({ review_status: reviewFilter || undefined, page_size: 50 }),
        apiClient.listEvaluationConfigs(),
      ]);
      setHallucinations(hallRes);
      setTools(toolRes);
      setOverview(ovRes);
      setReviews(revRes.items);
      setConfigs(cfgRes);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load evaluation analytics.");
    } finally {
      setLoading(false);
    }
  }, [reviewFilter]);

  useEffect(() => {
    void loadAnalytics();
  }, [loadAnalytics]);

  const categoryData = hallucinations
    ? Object.entries(hallucinations.by_category).map(([category, count]) => ({
        category,
        count,
      }))
    : [];

  const severityData = hallucinations
    ? Object.entries(hallucinations.by_severity).map(([severity, count]) => ({
        severity,
        count,
      }))
    : [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-100">Evaluation Analytics</h1>
          <p className="text-xs text-slate-400">
            Dedicated Hallucination Analytics, Tool & Retry Telemetry, Human Reviews, and Evaluator Weights
          </p>
        </div>

        <div className="flex flex-wrap gap-1.5 rounded-xl border border-slate-800 bg-slate-900 p-1">
          {(
            [
              ["hallucinations", "Hallucination Analytics", AlertTriangle],
              ["tools", "Tool & Retry Metrics", Wrench],
              ["reviews", "Human Reviews", CheckSquare],
              ["configs", "Evaluator Configs", Sliders],
            ] as const
          ).map(([id, label, Icon]) => (
            <button
              key={id}
              type="button"
              onClick={() => setTab(id)}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                tab === id
                  ? "bg-indigo-600 text-white"
                  : "text-slate-300 hover:bg-slate-800 hover:text-white"
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              {label}
            </button>
          ))}
        </div>
      </div>

      {error && <ErrorBanner message={error} onRetry={() => void loadAnalytics()} />}
      {loading && <LoadingSkeleton rows={6} />}

      {/* 1. Dedicated Hallucination Analytics Dashboard */}
      {!loading && tab === "hallucinations" && hallucinations && (
        <div className="space-y-6">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <KpiCard
              title="Hallucination Rate"
              value={`${hallucinations.hallucination_rate_percent.toFixed(1)}%`}
              subtitle={`${hallucinations.runs_with_hallucinations} of ${hallucinations.total_runs} runs affected`}
              accent="rose"
            />
            <KpiCard
              title="Total Findings"
              value={hallucinations.total_findings}
              subtitle="Linked to automated evaluations"
              accent="amber"
            />
            <KpiCard
              title="Affected Agents"
              value={Object.keys(hallucinations.hallucinations_per_agent).length}
              subtitle="Agent versions with findings"
              accent="indigo"
            />
            <KpiCard
              title="High / Critical Findings"
              value={
                (hallucinations.by_severity.high ?? 0) +
                (hallucinations.by_severity.critical ?? 0)
              }
              subtitle="Priority safety & grounding issues"
              accent="rose"
            />
          </div>

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <h2 className="text-sm font-semibold text-slate-100">
                Hallucinations by Category
              </h2>
              <p className="mb-3 text-xs text-slate-400">
                Factual Error, Unsupported Claim, Tool Misuse, Missing Information, Reasoning Failure
              </p>
              {categoryData.length === 0 ? (
                <EmptyState
                  title="Zero hallucination findings"
                  description="All evaluated runs are currently free of classified hallucinations."
                />
              ) : (
                <div className="h-60 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={categoryData} layout="vertical">
                      <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                      <XAxis type="number" stroke="#94a3b8" fontSize={11} />
                      <YAxis
                        dataKey="category"
                        type="category"
                        width={130}
                        stroke="#94a3b8"
                        fontSize={11}
                      />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: "#0f172a",
                          borderColor: "#334155",
                          borderRadius: "8px",
                          fontSize: "12px",
                        }}
                      />
                      <Bar dataKey="count" name="Findings" fill="#f43f5e" radius={[0, 4, 4, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>

            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <h2 className="text-sm font-semibold text-slate-100">
                Hallucination Trend Over Time
              </h2>
              <p className="mb-3 text-xs text-slate-400">
                Daily hallucination finding count and affected run rate (%)
              </p>
              {hallucinations.hallucination_trend.length === 0 ? (
                <EmptyState
                  title="No trend buckets yet"
                  description="Hallucination trend series appears after evaluations run."
                />
              ) : (
                <div className="h-60 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={hallucinations.hallucination_trend}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                      <XAxis dataKey="date" stroke="#94a3b8" fontSize={11} />
                      <YAxis stroke="#94a3b8" fontSize={11} />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: "#0f172a",
                          borderColor: "#334155",
                          borderRadius: "8px",
                          fontSize: "12px",
                        }}
                      />
                      <Line
                        type="monotone"
                        dataKey="findings"
                        name="Findings"
                        stroke="#f43f5e"
                        strokeWidth={2}
                      />
                      <Line
                        type="monotone"
                        dataKey="hallucination_rate_percent"
                        name="Rate %"
                        stroke="#fb923c"
                        strokeWidth={2}
                      />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>
          </div>

          {/* Severity, Agent & Dataset Breakdown */}
          <div className="grid grid-cols-1 gap-4 md:grid-cols-3 text-xs">
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <h3 className="font-semibold text-slate-100">By Severity</h3>
              <div className="mt-3 space-y-2">
                {severityData.length === 0 ? (
                  <p className="text-slate-400">No severity records yet.</p>
                ) : (
                  severityData.map((s) => (
                    <div key={s.severity} className="flex items-center justify-between">
                      <StatusBadge value={s.severity} />
                      <span className="font-mono text-slate-200">{s.count}</span>
                    </div>
                  ))
                )}
              </div>
            </div>

            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <h3 className="font-semibold text-slate-100">Hallucinations per Agent</h3>
              <div className="mt-3 space-y-2">
                {Object.entries(hallucinations.hallucinations_per_agent).length === 0 ? (
                  <p className="text-slate-400">None recorded.</p>
                ) : (
                  Object.entries(hallucinations.hallucinations_per_agent).map(([agent, cnt]) => (
                    <div key={agent} className="flex items-center justify-between">
                      <span className="font-mono text-slate-300">{agent}</span>
                      <span className="font-mono text-rose-300">{cnt}</span>
                    </div>
                  ))
                )}
              </div>
            </div>

            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <h3 className="font-semibold text-slate-100">Hallucinations per Dataset</h3>
              <div className="mt-3 space-y-2">
                {Object.entries(hallucinations.hallucinations_per_dataset).length === 0 ? (
                  <p className="text-slate-400">None recorded.</p>
                ) : (
                  Object.entries(hallucinations.hallucinations_per_dataset).map(([ds, cnt]) => (
                    <div key={ds} className="flex items-center justify-between">
                      <span className="font-mono text-slate-300">{ds}</span>
                      <span className="font-mono text-amber-300">{cnt}</span>
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* 2. Tool Selection, Execution & Retry Analytics */}
      {!loading && tab === "tools" && tools && (
        <div className="space-y-6">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
            <KpiCard
              title="Tool Selection Accuracy"
              value={`${tools.tool_selection_accuracy_percent.toFixed(1)}%`}
              accent="emerald"
            />
            <KpiCard
              title="Argument Accuracy"
              value={`${tools.tool_argument_accuracy_percent.toFixed(1)}%`}
              accent="indigo"
            />
            <KpiCard
              title="Tool Availability"
              value={
                tools.tool_availability_percent !== null
                  ? `${tools.tool_availability_percent.toFixed(1)}%`
                  : "N/A"
              }
              subtitle={`${tools.successful_tool_calls}/${tools.total_tool_calls} succeeded`}
              accent="sky"
            />
            <KpiCard
              title="Retry Success Rate"
              value={
                tools.retry_success_rate_percent !== null
                  ? `${tools.retry_success_rate_percent.toFixed(1)}%`
                  : "N/A"
              }
              subtitle={`${tools.retried_runs} retried runs · ${tools.total_retries} retries`}
              accent="amber"
            />
            <KpiCard
              title="Avg Tool Latency"
              value={`${tools.avg_tool_latency_ms.toFixed(1)} ms`}
              subtitle={`Timeouts: ${tools.timeout_count} · Rate limits: ${tools.rate_limit_count}`}
              accent="rose"
            />
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
            <h2 className="mb-3 text-sm font-semibold text-slate-100">Per-Tool Reliability</h2>
            {tools.by_tool.length === 0 ? (
              <EmptyState
                title="No tool calls recorded"
                description="Tool telemetry appears after agents execute tool calls."
              />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-slate-800 text-slate-400">
                      <th className="py-2 pr-4 font-medium">Tool Name</th>
                      <th className="py-2 pr-4 font-medium">Total Calls</th>
                      <th className="py-2 pr-4 font-medium">Succeeded</th>
                      <th className="py-2 pr-4 font-medium">Errors</th>
                      <th className="py-2 pr-4 font-medium">Success Rate</th>
                      <th className="py-2 font-medium">Avg Latency</th>
                    </tr>
                  </thead>
                  <tbody>
                    {tools.by_tool.map((t) => (
                      <tr key={t.tool_name} className="border-b border-slate-800/60">
                        <td className="py-2.5 pr-4 font-mono text-slate-100">{t.tool_name}</td>
                        <td className="py-2.5 pr-4 text-slate-300">{t.total_calls}</td>
                        <td className="py-2.5 pr-4 text-emerald-300">{t.successful_calls}</td>
                        <td className="py-2.5 pr-4 text-rose-300">{t.error_count}</td>
                        <td className="py-2.5 pr-4 font-mono text-slate-200">
                          {t.success_rate_percent.toFixed(1)}%
                        </td>
                        <td className="py-2.5 font-mono text-slate-300">
                          {t.avg_latency_ms.toFixed(1)} ms
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}

      {/* 3. Human Review Queue */}
      {!loading && tab === "reviews" && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-900/60 p-3">
            <div className="text-xs text-slate-300">
              {overview && (
                <>
                  Total Reviews: <strong className="text-white">{overview.human_reviews.total}</strong>{" "}
                  · Correct:{" "}
                  <strong className="text-emerald-300">{overview.human_reviews.correct}</strong> ·
                  Incorrect:{" "}
                  <strong className="text-rose-300">{overview.human_reviews.incorrect}</strong> ·
                  Needs Review:{" "}
                  <strong className="text-amber-300">{overview.human_reviews.needs_review}</strong>
                </>
              )}
            </div>
            <select
              aria-label="Filter human reviews"
              value={reviewFilter}
              onChange={(e) => setReviewFilter(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-slate-200"
            >
              <option value="">All Review Verdicts</option>
              <option value="Correct">Correct</option>
              <option value="Incorrect">Incorrect</option>
              <option value="Needs Review">Needs Review</option>
            </select>
          </div>

          {reviews.length === 0 ? (
            <EmptyState
              title="No human reviews recorded"
              description="Open any run in Agent Run Explorer or Visual Trace Explorer and click Human Review on any metric."
            />
          ) : (
            <div className="overflow-x-auto rounded-xl border border-slate-800 bg-slate-900/60">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-800 bg-slate-950/60 text-slate-400">
                    <th className="px-4 py-3 font-medium">Review ID</th>
                    <th className="px-4 py-3 font-medium">Reviewer</th>
                    <th className="px-4 py-3 font-medium">Verdict</th>
                    <th className="px-4 py-3 font-medium">Automated Score</th>
                    <th className="px-4 py-3 font-medium">Override Score</th>
                    <th className="px-4 py-3 font-medium">Override Reason / Notes</th>
                  </tr>
                </thead>
                <tbody>
                  {reviews.map((rev) => (
                    <tr key={rev.review_id} className="border-b border-slate-800/70">
                      <td className="px-4 py-3 font-mono text-indigo-300">
                        {rev.review_id.slice(0, 8)}…
                      </td>
                      <td className="px-4 py-3 text-slate-200">{rev.reviewer}</td>
                      <td className="px-4 py-3">
                        <StatusBadge value={rev.review_status} />
                      </td>
                      <td className="px-4 py-3 font-mono text-slate-300">
                        {rev.automated_score !== null ? rev.automated_score.toFixed(2) : "—"}
                      </td>
                      <td className="px-4 py-3 font-mono text-amber-300">
                        {rev.human_score !== null ? rev.human_score.toFixed(2) : "—"}
                      </td>
                      <td className="px-4 py-3 text-slate-300">
                        {rev.override_reason && (
                          <div className="font-medium text-slate-200">{rev.override_reason}</div>
                        )}
                        {rev.review_notes && (
                          <div className="text-slate-400">{rev.review_notes}</div>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* 4. Evaluator Configs & Metric Weights */}
      {!loading && tab === "configs" && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
          {configs.map((cfg) => (
            <div
              key={cfg.evaluator_type}
              className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 space-y-3 text-xs"
            >
              <div className="flex items-center justify-between">
                <span className="font-mono text-sm font-semibold text-slate-100">
                  {cfg.evaluator_type}
                </span>
                <StatusBadge value={cfg.is_enabled ? "completed" : "failed"} />
              </div>
              <div className="grid grid-cols-2 gap-2 text-slate-300">
                <div>Pass &ge; {cfg.pass_threshold.toFixed(2)}</div>
                <div>Partial &ge; {cfg.partial_threshold.toFixed(2)}</div>
                <div>Timeout: {cfg.timeout_seconds}s</div>
                <div>Max retries: {cfg.max_retries}</div>
              </div>
              {cfg.metric_weights && (
                <div>
                  <div className="mb-1 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                    Metric Weights
                  </div>
                  <div className="space-y-1 rounded-lg border border-slate-800 bg-slate-950/60 p-2.5">
                    {Object.entries(cfg.metric_weights).map(([metric, w]) => (
                      <div key={metric} className="flex justify-between font-mono text-[11px]">
                        <span className="text-slate-300">{metric}</span>
                        <span className="text-indigo-300">{w.toFixed(2)}</span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
