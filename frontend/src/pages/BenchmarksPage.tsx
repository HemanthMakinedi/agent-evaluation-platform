import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Download, Play, Plus } from "lucide-react";
import {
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
import { StatusBadge } from "../components/StatusBadge";
import type { AgentItem, BenchmarkRunItem, DatasetSummary } from "../types/api";

export function BenchmarksPage() {
  const [datasets, setDatasets] = useState<DatasetSummary[]>([]);
  const [runs, setRuns] = useState<BenchmarkRunItem[]>([]);
  const [agents, setAgents] = useState<AgentItem[]>([]);

  const [selectedDatasetId, setSelectedDatasetId] = useState("");
  const [selectedAgentId, setSelectedAgentId] = useState("");
  const [simProfile, setSimProfile] = useState("accurate");
  const [runningBenchmark, setRunningBenchmark] = useState(false);

  const [showCreateDataset, setShowCreateDataset] = useState(false);
  const [dsName, setDsName] = useState("agent-regression-suite");
  const [dsVersion, setDsVersion] = useState("1.0.0");
  const [dsDesc, setDsDesc] = useState("Core accuracy and tool-selection regression dataset");
  const [dsTask, setDsTask] = useState("What is the weather in Hyderabad?");
  const [dsExpectedTool, setDsExpectedTool] = useState("weather_tool");
  const [dsExpectedAnswer, setDsExpectedAnswer] = useState("Hyderabad is 29C and sunny.");

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadBenchmarks = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [dsRes, runRes, agRes] = await Promise.all([
        apiClient.listDatasets(),
        apiClient.listBenchmarkRuns(),
        apiClient.listAgents(),
      ]);
      setDatasets(dsRes);
      setRuns(runRes);
      setAgents(agRes.items);
      if (!selectedDatasetId && dsRes.length > 0) {
        setSelectedDatasetId(dsRes[0].dataset_id);
      }
      if (!selectedAgentId && agRes.items.length > 0) {
        setSelectedAgentId(agRes.items[0].agent_id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load benchmark data.");
    } finally {
      setLoading(false);
    }
  }, [selectedDatasetId, selectedAgentId]);

  useEffect(() => {
    void loadBenchmarks();
  }, [loadBenchmarks]);

  async function handleRunBenchmark(e: FormEvent) {
    e.preventDefault();
    if (!selectedDatasetId || !selectedAgentId) return;
    setRunningBenchmark(true);
    setError(null);
    setNotice(null);
    try {
      const created = await apiClient.runBenchmark({
        dataset_id: selectedDatasetId,
        agent_id: selectedAgentId,
        simulation_profile: simProfile,
      });
      setNotice(
        `Benchmark ${created.evaluation_run_id.slice(0, 8)}… completed for ${created.agent_name} (${created.agent_version}) · Pass rate: ${created.pass_rate?.toFixed(1)}%`
      );
      await loadBenchmarks();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to run benchmark.");
    } finally {
      setRunningBenchmark(false);
    }
  }

  async function handleCreateDataset(e: FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      const created = await apiClient.createDataset({
        dataset_name: dsName,
        dataset_version: dsVersion,
        description: dsDesc,
        items: [
          {
            task: dsTask,
            expected_intent: "solve_task",
            expected_tool: dsExpectedTool || undefined,
            expected_answer: dsExpectedAnswer || undefined,
            reference_contexts: dsExpectedAnswer ? [dsExpectedAnswer] : undefined,
          },
        ],
      });
      setShowCreateDataset(false);
      setSelectedDatasetId(created.dataset_id);
      setNotice(`Created dataset ${created.dataset_name} (${created.dataset_version}).`);
      await loadBenchmarks();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create dataset.");
    }
  }

  async function handleExportDataset(datasetId: string, name: string, version: string) {
    try {
      const bundle = await apiClient.exportDataset(datasetId);
      setNotice(
        `Exported ${name} (${version}): ${JSON.stringify(bundle).length} bytes ready.`
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to export dataset.");
    }
  }

  const latest = runs[0] ?? null;
  const computeRates = (r: BenchmarkRunItem) => {
    const passRate = r.pass_rate ?? 0;
    const failureRate = r.total_items > 0 ? (r.failed_items / r.total_items) * 100 : 0;
    const skippedRate = r.total_items > 0 ? (r.skipped_items / r.total_items) * 100 : 0;
    return { passRate, failureRate, skippedRate };
  };

  const chartData = runs.slice(0, 8).map((r) => {
    const rates = computeRates(r);
    return {
      run: `${r.agent_name}:${r.agent_version}`,
      passRate: Number(rates.passRate.toFixed(1)),
      failureRate: Number(rates.failureRate.toFixed(1)),
      skippedRate: Number(rates.skippedRate.toFixed(1)),
      hallucinationRate: Number((r.hallucination_rate ?? 0).toFixed(1)),
    };
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-100">
            Benchmark Explorer & Datasets
          </h1>
          <p className="text-xs text-slate-400">
            Execute versioned benchmarks, inspect pass/failure/skipped rates, and track historical regressions
          </p>
        </div>
        <button
          type="button"
          onClick={() => setShowCreateDataset((prev) => !prev)}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs font-medium text-slate-200 hover:bg-slate-800"
        >
          <Plus className="h-3.5 w-3.5" />
          New Dataset Version
        </button>
      </div>

      {notice && (
        <div className="rounded-lg border border-emerald-500/40 bg-emerald-950/30 p-3 text-xs text-emerald-200">
          {notice}
        </div>
      )}
      {error && <ErrorBanner message={error} onRetry={() => void loadBenchmarks()} />}

      {showCreateDataset && (
        <form
          onSubmit={handleCreateDataset}
          className="rounded-xl border border-slate-700 bg-slate-900/80 p-4 space-y-3"
        >
          <div className="text-sm font-semibold text-slate-100">Create Benchmark Dataset</div>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
            <div>
              <label className="block text-xs text-slate-400">Dataset Name</label>
              <input
                type="text"
                value={dsName}
                onChange={(e) => setDsName(e.target.value)}
                required
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
              />
            </div>
            <div>
              <label className="block text-xs text-slate-400">Version</label>
              <input
                type="text"
                value={dsVersion}
                onChange={(e) => setDsVersion(e.target.value)}
                required
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
              />
            </div>
            <div>
              <label className="block text-xs text-slate-400">Description</label>
              <input
                type="text"
                value={dsDesc}
                onChange={(e) => setDsDesc(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
              />
            </div>
          </div>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
            <div>
              <label className="block text-xs text-slate-400">Sample Task</label>
              <input
                type="text"
                value={dsTask}
                onChange={(e) => setDsTask(e.target.value)}
                required
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
              />
            </div>
            <div>
              <label className="block text-xs text-slate-400">Expected Tool</label>
              <input
                type="text"
                value={dsExpectedTool}
                onChange={(e) => setDsExpectedTool(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
              />
            </div>
            <div>
              <label className="block text-xs text-slate-400">Expected Answer</label>
              <input
                type="text"
                value={dsExpectedAnswer}
                onChange={(e) => setDsExpectedAnswer(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
              />
            </div>
          </div>
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setShowCreateDataset(false)}
              className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-300"
            >
              Cancel
            </button>
            <button
              type="submit"
              className="rounded-lg bg-indigo-600 px-4 py-1.5 text-xs font-medium text-white hover:bg-indigo-500"
            >
              Save Dataset
            </button>
          </div>
        </form>
      )}

      {/* Benchmark Execution Runner Form */}
      <form
        onSubmit={handleRunBenchmark}
        className="grid grid-cols-1 gap-3 rounded-xl border border-slate-800 bg-slate-900/70 p-4 md:grid-cols-4 md:items-end"
      >
        <div>
          <label className="block text-xs text-slate-400">Dataset Version</label>
          <select
            aria-label="Benchmark dataset"
            value={selectedDatasetId}
            onChange={(e) => setSelectedDatasetId(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
          >
            {datasets.map((ds) => (
              <option key={ds.dataset_id} value={ds.dataset_id}>
                {ds.dataset_name} ({ds.dataset_version}) · {ds.item_count} cases
              </option>
            ))}
          </select>
        </div>
        <div>
          <label className="block text-xs text-slate-400">Agent Version</label>
          <select
            aria-label="Benchmark agent"
            value={selectedAgentId}
            onChange={(e) => setSelectedAgentId(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
          >
            {agents.map((a) => (
              <option key={a.agent_id} value={a.agent_id}>
                {a.agent_name} ({a.agent_version})
              </option>
            ))}
          </select>
        </div>
        <div>
          <label className="block text-xs text-slate-400">Execution Profile</label>
          <select
            aria-label="Simulation profile"
            value={simProfile}
            onChange={(e) => setSimProfile(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
          >
            <option value="accurate">accurate (baseline pass)</option>
            <option value="degraded">degraded (regression test)</option>
          </select>
        </div>
        <button
          type="submit"
          disabled={runningBenchmark || datasets.length === 0 || agents.length === 0}
          className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-xs font-medium text-white hover:bg-indigo-500 disabled:opacity-50"
        >
          <Play className="h-3.5 w-3.5" />
          {runningBenchmark ? "Running..." : "Run Benchmark"}
        </button>
      </form>

      {loading ? (
        <LoadingSkeleton rows={6} />
      ) : (
        <>
          {/* Latest Benchmark Summary Cards */}
          {latest && (
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
              <KpiCard
                title="Pass Rate"
                value={`${computeRates(latest).passRate.toFixed(1)}%`}
                subtitle={`${latest.passed_items}/${latest.total_items} passed`}
                accent="emerald"
              />
              <KpiCard
                title="Failure Rate"
                value={`${computeRates(latest).failureRate.toFixed(1)}%`}
                subtitle={`${latest.failed_items}/${latest.total_items} failed`}
                accent="rose"
              />
              <KpiCard
                title="Skipped Rate"
                value={`${computeRates(latest).skippedRate.toFixed(1)}%`}
                subtitle={`${latest.skipped_items}/${latest.total_items} skipped`}
                accent="amber"
              />
              <KpiCard
                title="Average Score"
                value={
                  latest.average_score !== null
                    ? `${(latest.average_score * 100).toFixed(1)}%`
                    : "N/A"
                }
                subtitle={`Config: ${latest.evaluation_config_version}`}
                accent="indigo"
              />
              <KpiCard
                title="Hallucination Rate"
                value={`${(latest.hallucination_rate ?? 0).toFixed(1)}%`}
                subtitle={`Tool accuracy: ${(latest.tool_accuracy ?? 0).toFixed(1)}%`}
                accent="rose"
              />
            </div>
          )}

          {/* Benchmark Trend Chart */}
          {chartData.length > 0 && (
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <h2 className="mb-3 text-sm font-semibold text-slate-100">
                Benchmark Pass, Failure, Skipped & Hallucination Rates (%)
              </h2>
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis dataKey="run" stroke="#94a3b8" fontSize={11} />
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
                    <Bar dataKey="passRate" name="Pass Rate %" fill="#10b981" radius={[4, 4, 0, 0]} isAnimationActive={false} />
                    <Bar
                      dataKey="failureRate"
                      name="Failure Rate %"
                      fill="#f43f5e"
                      radius={[4, 4, 0, 0]}
                      isAnimationActive={false}
                    />
                    <Bar
                      dataKey="skippedRate"
                      name="Skipped Rate %"
                      fill="#f59e0b"
                      radius={[4, 4, 0, 0]}
                      isAnimationActive={false}
                    />
                    <Bar
                      dataKey="hallucinationRate"
                      name="Hallucination Rate %"
                      fill="#fb7185"
                      radius={[4, 4, 0, 0]}
                      isAnimationActive={false}
                    />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}

          {/* Historical Benchmark Runs Table */}
          <div className="rounded-xl border border-slate-800 bg-slate-900/60 overflow-hidden">
            <div className="border-b border-slate-800 px-4 py-3 text-sm font-semibold text-slate-100">
              Benchmark Execution History ({runs.length})
            </div>
            {runs.length === 0 ? (
              <div className="p-4">
                <EmptyState
                  title="No benchmark runs yet"
                  description="Create a dataset and execute your first benchmark run above."
                />
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-slate-800 bg-slate-950/60 text-slate-400">
                      <th className="px-4 py-2.5 font-medium">Dataset</th>
                      <th className="px-4 py-2.5 font-medium">Agent Version</th>
                      <th className="px-4 py-2.5 font-medium">Config Ver</th>
                      <th className="px-4 py-2.5 font-medium">Average Score</th>
                      <th className="px-4 py-2.5 font-medium">Pass Rate</th>
                      <th className="px-4 py-2.5 font-medium">Failure Rate</th>
                      <th className="px-4 py-2.5 font-medium">Skipped Rate</th>
                      <th className="px-4 py-2.5 font-medium">Hallucination Rate</th>
                      <th className="px-4 py-2.5 font-medium">Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {runs.map((r) => {
                      const rates = computeRates(r);
                      return (
                        <tr key={r.evaluation_run_id} className="border-b border-slate-800/70">
                          <td className="px-4 py-3 text-slate-200">
                            {r.dataset_name}{" "}
                            <span className="font-mono text-slate-400">
                              ({r.dataset_version})
                            </span>
                          </td>
                          <td className="px-4 py-3 text-slate-200">
                            {r.agent_name}{" "}
                            <span className="rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[11px]">
                              {r.agent_version}
                            </span>
                          </td>
                          <td className="px-4 py-3 font-mono text-slate-400">
                            {r.evaluation_config_version}
                          </td>
                          <td className="px-4 py-3 font-mono text-slate-100">
                            {r.average_score !== null ? r.average_score.toFixed(2) : "—"}
                          </td>
                          <td className="px-4 py-3 font-mono text-emerald-300">
                            {rates.passRate.toFixed(1)}% ({r.passed_items})
                          </td>
                          <td className="px-4 py-3 font-mono text-rose-300">
                            {rates.failureRate.toFixed(1)}% ({r.failed_items})
                          </td>
                          <td className="px-4 py-3 font-mono text-amber-300">
                            {rates.skippedRate.toFixed(1)}% ({r.skipped_items})
                          </td>
                          <td className="px-4 py-3 font-mono text-rose-300">
                            {(r.hallucination_rate ?? 0).toFixed(1)}%
                          </td>
                          <td className="px-4 py-3">
                            <StatusBadge value={r.status} />
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          {/* Dataset Version Catalog */}
          <div className="rounded-xl border border-slate-800 bg-slate-900/60 overflow-hidden">
            <div className="border-b border-slate-800 px-4 py-3 text-sm font-semibold text-slate-100">
              Dataset Versions ({datasets.length})
            </div>
            {datasets.length === 0 ? (
              <div className="p-4">
                <EmptyState
                  title="No benchmark datasets registered"
                  description="Click New Dataset Version to register benchmark test cases."
                />
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-slate-800 bg-slate-950/60 text-slate-400">
                      <th className="px-4 py-2.5 font-medium">Dataset Name</th>
                      <th className="px-4 py-2.5 font-medium">Version</th>
                      <th className="px-4 py-2.5 font-medium">Items</th>
                      <th className="px-4 py-2.5 font-medium">Description</th>
                      <th className="px-4 py-2.5 font-medium text-right">Export</th>
                    </tr>
                  </thead>
                  <tbody>
                    {datasets.map((ds) => (
                      <tr key={ds.dataset_id} className="border-b border-slate-800/70">
                        <td className="px-4 py-2.5 font-medium text-slate-100">
                          {ds.dataset_name}
                        </td>
                        <td className="px-4 py-2.5 font-mono text-indigo-300">
                          {ds.dataset_version}
                        </td>
                        <td className="px-4 py-2.5 text-slate-300">{ds.item_count}</td>
                        <td className="px-4 py-2.5 text-slate-400">
                          {ds.description ?? "—"}
                        </td>
                        <td className="px-4 py-2.5 text-right">
                          <button
                            type="button"
                            onClick={() =>
                              void handleExportDataset(
                                ds.dataset_id,
                                ds.dataset_name,
                                ds.dataset_version
                              )
                            }
                            className="inline-flex items-center gap-1 rounded border border-slate-700 px-2.5 py-1 text-[11px] text-slate-200 hover:bg-slate-800"
                          >
                            <Download className="h-3 w-3" />
                            JSON
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </>
      )}
    </div>
  );
}
