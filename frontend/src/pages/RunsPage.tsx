import { useCallback, useEffect, useState, type FormEvent } from "react";
import { GitBranch, Plus, Search } from "lucide-react";
import { apiClient } from "../api/client";
import { EvaluatorComparisonPanel } from "../components/EvaluatorComparisonPanel";
import { EmptyState, ErrorBanner, LoadingSkeleton } from "../components/FeedbackStates";
import { HumanReviewModal } from "../components/HumanReviewModal";
import { StatusBadge } from "../components/StatusBadge";
import type {
  AgentItem,
  AgentRunDetail,
  AgentRunSummary,
  RunEvaluatorComparisonResponse,
} from "../types/api";

interface RunsPageProps {
  onOpenTrace: (runId: string) => void;
}

export function RunsPage({ onOpenTrace }: RunsPageProps) {
  const [runs, setRuns] = useState<AgentRunSummary[]>([]);
  const [agents, setAgents] = useState<AgentItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [agentFilter, setAgentFilter] = useState("");

  const [selectedRun, setSelectedRun] = useState<AgentRunDetail | null>(null);
  const [comparison, setComparison] = useState<RunEvaluatorComparisonResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [detailLoading, setDetailLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [showCreate, setShowCreate] = useState(false);
  const [formAgentId, setFormAgentId] = useState("");
  const [formTask, setFormTask] = useState("What is the weather in Hyderabad?");
  const [formExpectedTool, setFormExpectedTool] = useState("weather_tool");
  const [formActualTool, setFormActualTool] = useState("weather_tool");
  const [formExpectedAnswer, setFormExpectedAnswer] = useState(
    "Current weather in Hyderabad is 29C and sunny."
  );
  const [formActualAnswer, setFormActualAnswer] = useState(
    "Current weather in Hyderabad is 29C and sunny."
  );
  const [submittingRun, setSubmittingRun] = useState(false);

  const [reviewTarget, setReviewTarget] = useState<{
    evaluationId: string;
    metricName: string;
    score: number | null;
  } | null>(null);
  const [reviewNotice, setReviewNotice] = useState<string | null>(null);

  const loadRuns = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [runsRes, agentsRes] = await Promise.all([
        apiClient.listRuns({
          search: search.trim() || undefined,
          status: statusFilter || undefined,
          agent_name: agentFilter || undefined,
          page,
          page_size: 15,
        }),
        apiClient.listAgents(),
      ]);
      setRuns(runsRes.items);
      setTotal(runsRes.total);
      setTotalPages(Math.max(1, runsRes.total_pages));
      setAgents(agentsRes.items);
      if (!formAgentId && agentsRes.items.length > 0) {
        setFormAgentId(agentsRes.items[0].agent_id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load agent runs.");
    } finally {
      setLoading(false);
    }
  }, [search, statusFilter, agentFilter, page, formAgentId]);

  useEffect(() => {
    void loadRuns();
  }, [loadRuns]);

  async function inspectRun(runId: string) {
    setDetailLoading(true);
    setReviewNotice(null);
    try {
      const [detail, comp] = await Promise.all([
        apiClient.getRunDetail(runId),
        apiClient.compareRunEvaluators(runId),
      ]);
      setSelectedRun(detail);
      setComparison(comp);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to inspect run details.");
    } finally {
      setDetailLoading(false);
    }
  }

  async function handleCreateRun(e: FormEvent) {
    e.preventDefault();
    if (!formAgentId) return;
    setSubmittingRun(true);
    setError(null);
    try {
      const created = await apiClient.createRun({
        agent_id: formAgentId,
        task: formTask,
        expected_intent: "solve_task",
        actual_intent: "solve_task",
        expected_tool: formExpectedTool || undefined,
        actual_tool: formActualTool || undefined,
        expected_answer: formExpectedAnswer || undefined,
        actual_answer: formActualAnswer || undefined,
        expected_outcome: "success",
        actual_outcome: "success",
        retrieved_contexts: formExpectedAnswer ? [formExpectedAnswer] : [],
        status: "completed",
        steps: [
          {
            step_type: "user_task",
            sequence_order: 1,
            input_payload: { task: formTask },
            latency_ms: 8,
            status: "success",
          },
          {
            step_type: "tool_selection",
            sequence_order: 2,
            output_payload: { selected_tool: formActualTool },
            latency_ms: 14,
            status: "success",
          },
          {
            step_type: "tool_call",
            sequence_order: 3,
            input_payload: { task: formTask },
            output_payload: { result: formActualAnswer },
            latency_ms: 42,
            status: "success",
          },
          {
            step_type: "final_answer",
            sequence_order: 4,
            output_payload: { answer: formActualAnswer },
            latency_ms: 18,
            status: "success",
          },
        ],
        tool_calls: formActualTool
          ? [
              {
                tool_name: formActualTool,
                expected_tool_name: formExpectedTool || undefined,
                status: "success",
                response_payload: { answer: formActualAnswer },
                latency_ms: 42,
                step_sequence_order: 3,
              },
            ]
          : [],
      });
      setShowCreate(false);
      await loadRuns();
      await inspectRun(created.run_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create run.");
    } finally {
      setSubmittingRun(false);
    }
  }

  const uniqueAgentNames = Array.from(new Set(agents.map((a) => a.agent_name)));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-100">Agent Run Explorer</h1>
          <p className="text-xs text-slate-400">
            Search executed agent runs, inspect Expected vs Actual outcomes, and compare evaluators
          </p>
        </div>
        <button
          type="button"
          onClick={() => setShowCreate((prev) => !prev)}
          className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-2 text-xs font-medium text-white hover:bg-indigo-500"
        >
          <Plus className="h-3.5 w-3.5" />
          Record Agent Run
        </button>
      </div>

      {showCreate && (
        <form
          onSubmit={handleCreateRun}
          className="rounded-xl border border-slate-700 bg-slate-900/80 p-4 space-y-3"
        >
          <div className="text-sm font-semibold text-slate-100">Submit Executed Agent Run</div>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
            <div>
              <label className="block text-xs text-slate-400">Agent Version</label>
              <select
                value={formAgentId}
                onChange={(e) => setFormAgentId(e.target.value)}
                required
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
              <label className="block text-xs text-slate-400">Expected Tool</label>
              <input
                type="text"
                value={formExpectedTool}
                onChange={(e) => setFormExpectedTool(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
              />
            </div>
            <div>
              <label className="block text-xs text-slate-400">Actual Tool</label>
              <input
                type="text"
                value={formActualTool}
                onChange={(e) => setFormActualTool(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
              />
            </div>
          </div>
          <div>
            <label className="block text-xs text-slate-400">Task Prompt</label>
            <input
              type="text"
              value={formTask}
              onChange={(e) => setFormTask(e.target.value)}
              required
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
            />
          </div>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            <div>
              <label className="block text-xs text-slate-400">Expected Answer</label>
              <textarea
                rows={2}
                value={formExpectedAnswer}
                onChange={(e) => setFormExpectedAnswer(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
              />
            </div>
            <div>
              <label className="block text-xs text-slate-400">Actual Answer</label>
              <textarea
                rows={2}
                value={formActualAnswer}
                onChange={(e) => setFormActualAnswer(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
              />
            </div>
          </div>
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setShowCreate(false)}
              className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-300"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submittingRun || agents.length === 0}
              className="rounded-lg bg-indigo-600 px-4 py-1.5 text-xs font-medium text-white hover:bg-indigo-500 disabled:opacity-50"
            >
              {submittingRun ? "Submitting..." : "Submit & Evaluate"}
            </button>
          </div>
        </form>
      )}

      {/* Filters */}
      <div className="flex flex-wrap items-center gap-3 rounded-xl border border-slate-800 bg-slate-900/60 p-3">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-3.5 w-3.5 text-slate-500" />
          <input
            type="text"
            value={search}
            onChange={(e) => {
              setPage(1);
              setSearch(e.target.value);
            }}
            placeholder="Search run ID, task, or answer..."
            className="w-full rounded-lg border border-slate-800 bg-slate-950 py-1.5 pl-8 pr-3 text-xs text-slate-100 focus:border-indigo-500 focus:outline-none"
          />
        </div>
        <select
          aria-label="Filter by agent"
          value={agentFilter}
          onChange={(e) => {
            setPage(1);
            setAgentFilter(e.target.value);
          }}
          className="rounded-lg border border-slate-800 bg-slate-950 px-3 py-1.5 text-xs text-slate-200"
        >
          <option value="">All Agents</option>
          {uniqueAgentNames.map((name) => (
            <option key={name} value={name}>
              {name}
            </option>
          ))}
        </select>
        <select
          aria-label="Filter by status"
          value={statusFilter}
          onChange={(e) => {
            setPage(1);
            setStatusFilter(e.target.value);
          }}
          className="rounded-lg border border-slate-800 bg-slate-950 px-3 py-1.5 text-xs text-slate-200"
        >
          <option value="">All Statuses</option>
          <option value="completed">completed</option>
          <option value="failed">failed</option>
          <option value="running">running</option>
          <option value="created">created</option>
        </select>
      </div>

      {error && <ErrorBanner message={error} onRetry={() => void loadRuns()} />}

      {loading ? (
        <LoadingSkeleton rows={5} />
      ) : runs.length === 0 ? (
        <EmptyState
          title="No matching agent runs"
          description="Adjust filters or record a new agent run to inspect evaluations."
        />
      ) : (
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-800 bg-slate-950/60 text-slate-400">
                  <th className="px-4 py-3 font-medium">Run ID</th>
                  <th className="px-4 py-3 font-medium">Agent</th>
                  <th className="px-4 py-3 font-medium">Task</th>
                  <th className="px-4 py-3 font-medium">Tool</th>
                  <th className="px-4 py-3 font-medium">Status</th>
                  <th className="px-4 py-3 font-medium">Latency</th>
                  <th className="px-4 py-3 font-medium">Score</th>
                  <th className="px-4 py-3 font-medium text-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                {runs.map((run) => (
                  <tr
                    key={run.run_id}
                    className={`border-b border-slate-800/70 transition-colors hover:bg-slate-800/40 ${
                      selectedRun?.run_id === run.run_id ? "bg-indigo-500/10" : ""
                    }`}
                  >
                    <td className="px-4 py-3 font-mono text-indigo-300">
                      {run.run_id.slice(0, 8)}…
                    </td>
                    <td className="px-4 py-3 text-slate-200">
                      {run.agent.agent_name}{" "}
                      <span className="rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[11px] text-slate-300">
                        {run.agent.agent_version}
                      </span>
                    </td>
                    <td className="max-w-xs truncate px-4 py-3 text-slate-200">{run.task}</td>
                    <td className="px-4 py-3 font-mono text-slate-300">
                      {run.actual_tool ?? "—"}
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge value={run.status} />
                    </td>
                    <td className="px-4 py-3 text-slate-300">
                      {run.total_latency_ms.toFixed(1)} ms
                    </td>
                    <td className="px-4 py-3 font-mono font-semibold text-slate-100">
                      {run.average_score !== null ? run.average_score.toFixed(2) : "—"}
                    </td>
                    <td className="px-4 py-3 text-right space-x-2">
                      <button
                        type="button"
                        onClick={() => void inspectRun(run.run_id)}
                        className="rounded border border-slate-700 px-2.5 py-1 text-[11px] font-medium text-slate-200 hover:bg-slate-800"
                      >
                        Inspect
                      </button>
                      <button
                        type="button"
                        onClick={() => onOpenTrace(run.run_id)}
                        className="inline-flex items-center gap-1 rounded border border-indigo-500/40 bg-indigo-500/15 px-2.5 py-1 text-[11px] font-medium text-indigo-200 hover:bg-indigo-500/25"
                      >
                        <GitBranch className="h-3 w-3" />
                        Trace
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="flex items-center justify-between border-t border-slate-800 px-4 py-2.5 text-xs text-slate-400">
            <span>
              Total: {total} run(s) · Page {page} of {totalPages}
            </span>
            <div className="flex gap-2">
              <button
                type="button"
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="rounded border border-slate-700 px-2.5 py-1 disabled:opacity-40"
              >
                Prev
              </button>
              <button
                type="button"
                disabled={page >= totalPages}
                onClick={() => setPage((p) => p + 1)}
                className="rounded border border-slate-700 px-2.5 py-1 disabled:opacity-40"
              >
                Next
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Selected Run Inspector + Side-by-Side Evaluator Comparison */}
      {detailLoading && <LoadingSkeleton rows={4} />}
      {!detailLoading && selectedRun && (
        <div className="space-y-6 rounded-xl border border-slate-800 bg-slate-900/70 p-5">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
            <div>
              <h2 className="text-base font-semibold text-slate-100">
                Run Detail: <span className="font-mono text-indigo-300">{selectedRun.run_id}</span>
              </h2>
              <p className="text-xs text-slate-400">
                {selectedRun.agent.agent_name} ({selectedRun.agent.agent_version}) · Retries:{" "}
                {selectedRun.retry_count} · Immutable Trace:{" "}
                {selectedRun.is_trace_immutable ? "Yes" : "No"}
              </p>
            </div>
            <button
              type="button"
              onClick={() => onOpenTrace(selectedRun.run_id)}
              className="rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-500"
            >
              Open Visual Trace Timeline
            </button>
          </div>

          {reviewNotice && (
            <div className="rounded-lg border border-emerald-500/40 bg-emerald-950/30 p-3 text-xs text-emerald-200">
              {reviewNotice}
            </div>
          )}

          {/* Expected vs Actual Analysis */}
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 text-xs">
            <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 space-y-1.5">
              <div className="font-semibold text-slate-200">Expected Baseline</div>
              <div>
                <span className="text-slate-400">Intent:</span>{" "}
                <span className="font-mono text-slate-200">
                  {selectedRun.expected_intent ?? "—"}
                </span>
              </div>
              <div>
                <span className="text-slate-400">Tool:</span>{" "}
                <span className="font-mono text-slate-200">
                  {selectedRun.expected_tool ?? "—"}
                </span>
              </div>
              <div>
                <span className="text-slate-400">Answer:</span>{" "}
                <span className="text-slate-200">{selectedRun.expected_answer ?? "—"}</span>
              </div>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 space-y-1.5">
              <div className="font-semibold text-slate-200">Actual Agent Output</div>
              <div>
                <span className="text-slate-400">Intent:</span>{" "}
                <span className="font-mono text-slate-200">
                  {selectedRun.actual_intent ?? "—"}
                </span>
              </div>
              <div>
                <span className="text-slate-400">Tool:</span>{" "}
                <span className="font-mono text-slate-200">
                  {selectedRun.actual_tool ?? "—"}
                </span>
              </div>
              <div>
                <span className="text-slate-400">Answer:</span>{" "}
                <span className="text-slate-200">{selectedRun.actual_answer ?? "—"}</span>
              </div>
            </div>
          </div>

          {selectedRun.hallucination_findings.length > 0 && (
            <div className="space-y-2">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-rose-300">
                Detected Hallucination Findings ({selectedRun.hallucination_findings.length})
              </h3>
              <div className="grid grid-cols-1 gap-2 md:grid-cols-2">
                {selectedRun.hallucination_findings.map((finding) => (
                  <div
                    key={finding.finding_id}
                    className="rounded-lg border border-rose-500/30 bg-rose-950/20 p-3 text-xs"
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-rose-200">{finding.category}</span>
                      <StatusBadge value={finding.severity} />
                    </div>
                    <p className="mt-1 text-slate-300">{finding.explanation}</p>
                  </div>
                ))}
              </div>
            </div>
          )}

          {comparison && (
            <EvaluatorComparisonPanel
              comparison={comparison}
              onReviewMetric={(evaluationId, metricName, score) =>
                setReviewTarget({ evaluationId, metricName, score })
              }
            />
          )}
        </div>
      )}

      {reviewTarget && (
        <HumanReviewModal
          evaluationId={reviewTarget.evaluationId}
          metricName={reviewTarget.metricName}
          automatedScore={reviewTarget.score}
          onClose={() => setReviewTarget(null)}
          onSubmitted={(created) => {
            setReviewTarget(null);
            setReviewNotice(
              `Saved human review (${created.review_status}) by ${created.reviewer} for evaluation ${created.evaluation_id_str.slice(0, 8)}…`
            );
          }}
        />
      )}
    </div>
  );
}
