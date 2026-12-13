import { useCallback, useEffect, useState } from "react";
import { Lock, Package, Pause, Play, RotateCcw, SkipBack, SkipForward, Wrench } from "lucide-react";
import { apiClient } from "../api/client";
import { EvaluatorComparisonPanel } from "../components/EvaluatorComparisonPanel";
import { EmptyState, ErrorBanner, LoadingSkeleton } from "../components/FeedbackStates";
import { HumanReviewModal } from "../components/HumanReviewModal";
import { StatusBadge } from "../components/StatusBadge";
import type {
  AgentRunSummary,
  ReplayableTraceResponse,
  RunEvaluatorComparisonResponse,
} from "../types/api";

interface TraceExplorerPageProps {
  initialRunId?: string | null;
}

const STEP_STYLE: Record<string, string> = {
  user_task: "border-sky-500/50 bg-sky-500/15 text-sky-300",
  reasoning: "border-purple-500/50 bg-purple-500/15 text-purple-300",
  tool_selection: "border-indigo-500/50 bg-indigo-500/15 text-indigo-300",
  tool_call: "border-amber-500/50 bg-amber-500/15 text-amber-300",
  tool_response: "border-teal-500/50 bg-teal-500/15 text-teal-300",
  retry: "border-orange-500/50 bg-orange-500/15 text-orange-300",
  error: "border-rose-500/50 bg-rose-500/15 text-rose-300",
  final_answer: "border-emerald-500/50 bg-emerald-500/15 text-emerald-300",
  evaluation: "border-cyan-500/50 bg-cyan-500/15 text-cyan-300",
};

export function TraceExplorerPage({ initialRunId }: TraceExplorerPageProps) {
  const [runs, setRuns] = useState<AgentRunSummary[]>([]);
  const [selectedRunId, setSelectedRunId] = useState<string>(initialRunId ?? "");
  const [trace, setTrace] = useState<ReplayableTraceResponse | null>(null);
  const [comparison, setComparison] = useState<RunEvaluatorComparisonResponse | null>(null);

  const [activeStepIdx, setActiveStepIdx] = useState<number>(0);
  const [isPlaying, setIsPlaying] = useState<boolean>(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [reviewTarget, setReviewTarget] = useState<{
    evaluationId: string;
    metricName: string;
    score: number | null;
  } | null>(null);
  const [reviewBanner, setReviewBanner] = useState<string | null>(null);

  const loadRunListAndTrace = useCallback(async (targetRunId?: string) => {
    setLoading(true);
    setError(null);
    try {
      const list = await apiClient.listRuns({ page: 1, page_size: 30 });
      setRuns(list.items);
      const runToLoad = targetRunId || selectedRunId || list.items[0]?.run_id || "";
      setSelectedRunId(runToLoad);
      if (runToLoad) {
        const [traceData, compData] = await Promise.all([
          apiClient.getRunTrace(runToLoad),
          apiClient.compareRunEvaluators(runToLoad),
        ]);
        setTrace(traceData);
        setComparison(compData);
        setActiveStepIdx(0);
        setIsPlaying(false);
      } else {
        setTrace(null);
        setComparison(null);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load execution trace.");
    } finally {
      setLoading(false);
    }
  }, [selectedRunId]);

  useEffect(() => {
    void loadRunListAndTrace(initialRunId ?? undefined);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initialRunId]);

  useEffect(() => {
    if (!isPlaying || !trace || trace.steps.length === 0) return;
    const timer = window.setInterval(() => {
      setActiveStepIdx((prev) => {
        if (prev >= trace.steps.length - 1) {
          setIsPlaying(false);
          return prev;
        }
        return prev + 1;
      });
    }, 900);
    return () => window.clearInterval(timer);
  }, [isPlaying, trace]);

  async function handleSelectRun(runId: string) {
    setSelectedRunId(runId);
    setIsPlaying(false);
    setReviewBanner(null);
    if (!runId) return;
    setLoading(true);
    setError(null);
    try {
      const [traceData, compData] = await Promise.all([
        apiClient.getRunTrace(runId),
        apiClient.compareRunEvaluators(runId),
      ]);
      setTrace(traceData);
      setComparison(compData);
      setActiveStepIdx(0);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load trace.");
    } finally {
      setLoading(false);
    }
  }

  const maxStepLatency = Math.max(
    1,
    ...(trace?.steps.map((s) => s.latency_ms) ?? [1])
  );
  const activeStep = trace?.steps[activeStepIdx] ?? null;

  const uniqueArtifacts = Array.from(
    new Map(
      (trace?.evaluations ?? [])
        .flatMap((ev) => ev.artifacts ?? [])
        .map((art) => [art.artifact_id, art])
    ).values()
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-100">Visual Trace Explorer</h1>
          <p className="text-xs text-slate-400">
            Interactive chronological timeline replay, latency waterfall, tool calls, and evaluation attribution
          </p>
        </div>

        <select
          aria-label="Select run trace"
          value={selectedRunId}
          onChange={(e) => void handleSelectRun(e.target.value)}
          className="min-w-[260px] rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-slate-100"
        >
          <option value="">Select an Agent Run...</option>
          {runs.map((r) => (
            <option key={r.run_id} value={r.run_id}>
              {r.agent.agent_name} ({r.agent.agent_version}) · {r.task.slice(0, 42)} [{r.run_id.slice(0, 8)}]
            </option>
          ))}
        </select>
      </div>

      {error && (
        <ErrorBanner message={error} onRetry={() => void loadRunListAndTrace(selectedRunId)} />
      )}

      {reviewBanner && (
        <div className="rounded-lg border border-emerald-500/40 bg-emerald-950/30 p-3 text-xs text-emerald-200">
          {reviewBanner}
        </div>
      )}

      {loading ? (
        <LoadingSkeleton rows={6} />
      ) : !trace ? (
        <EmptyState
          title="No trace selected"
          description="Record a run or pick a run from the selector above to inspect its step-by-step execution timeline."
        />
      ) : (
        <div className="space-y-6">
          {/* Trace Header & Replay Controls */}
          <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-800 bg-slate-900/70 p-4">
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-mono text-sm font-semibold text-indigo-300">
                  {trace.run_id}
                </span>
                <StatusBadge value={trace.status} />
                {trace.is_immutable && (
                  <span className="inline-flex items-center gap-1 rounded-full border border-slate-700 bg-slate-800 px-2.5 py-0.5 text-[11px] text-slate-300">
                    <Lock className="h-3 w-3" />
                    Immutable Trace
                  </span>
                )}
              </div>
              <div className="text-xs text-slate-300">
                Agent: <span className="font-medium">{trace.agent_name}</span> ({trace.agent_version}) ·
                Task: <span className="text-slate-100">{trace.task}</span> · Total Latency:{" "}
                <span className="font-mono">{trace.total_latency_ms.toFixed(1)} ms</span> · Retries:{" "}
                <span className="font-mono">{trace.retry_count}</span>
              </div>
            </div>

            {trace.steps.length > 0 && (
              <div className="flex items-center gap-1.5" role="group" aria-label="Trace replay controls">
                <button
                  type="button"
                  onClick={() => {
                    setIsPlaying(false);
                    setActiveStepIdx(0);
                  }}
                  title="Reset replay"
                  className="rounded-lg border border-slate-700 bg-slate-950 p-2 text-slate-200 hover:bg-slate-800"
                >
                  <RotateCcw className="h-3.5 w-3.5" />
                </button>
                <button
                  type="button"
                  disabled={activeStepIdx <= 0}
                  onClick={() => {
                    setIsPlaying(false);
                    setActiveStepIdx((i) => Math.max(0, i - 1));
                  }}
                  title="Previous step"
                  className="rounded-lg border border-slate-700 bg-slate-950 p-2 text-slate-200 hover:bg-slate-800 disabled:opacity-40"
                >
                  <SkipBack className="h-3.5 w-3.5" />
                </button>
                <button
                  type="button"
                  onClick={() => setIsPlaying((p) => !p)}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-500"
                >
                  {isPlaying ? (
                    <>
                      <Pause className="h-3.5 w-3.5" /> Pause
                    </>
                  ) : (
                    <>
                      <Play className="h-3.5 w-3.5" /> Play Replay
                    </>
                  )}
                </button>
                <button
                  type="button"
                  disabled={activeStepIdx >= trace.steps.length - 1}
                  onClick={() => {
                    setIsPlaying(false);
                    setActiveStepIdx((i) => Math.min(trace.steps.length - 1, i + 1));
                  }}
                  title="Next step"
                  className="rounded-lg border border-slate-700 bg-slate-950 p-2 text-slate-200 hover:bg-slate-800 disabled:opacity-40"
                >
                  <SkipForward className="h-3.5 w-3.5" />
                </button>
                <span className="ml-2 font-mono text-xs text-slate-400">
                  Step {activeStepIdx + 1}/{trace.steps.length}
                </span>
              </div>
            )}
          </div>

          {/* Visual Timeline + Step Inspector Split View */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
            {/* Timeline Rail */}
            <div className="lg:col-span-7 rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <h2 className="mb-4 text-sm font-semibold text-slate-100">
                Execution Timeline & Latency Waterfall
              </h2>
              {trace.steps.length === 0 ? (
                <EmptyState
                  title="No trace steps recorded"
                  description="This run completed without granular step spans."
                />
              ) : (
                <ol className="relative ml-3 space-y-4 border-l border-slate-700 pl-6">
                  {trace.steps.map((step, idx) => {
                    const isSelected = idx === activeStepIdx;
                    const badgeStyle =
                      STEP_STYLE[step.step_type] ??
                      "border-slate-600 bg-slate-800 text-slate-200";
                    const widthPct = Math.max(
                      6,
                      Math.round((step.latency_ms / maxStepLatency) * 100)
                    );
                    return (
                      <li key={step.step_id} className="relative">
                        <span
                          className={`absolute -left-[31px] top-3 flex h-5 w-5 items-center justify-center rounded-full border text-[10px] font-bold ${
                            isSelected
                              ? "border-indigo-400 bg-indigo-500 text-white"
                              : "border-slate-700 bg-slate-900 text-slate-400"
                          }`}
                        >
                          {step.sequence_order}
                        </span>

                        <button
                          type="button"
                          onClick={() => {
                            setIsPlaying(false);
                            setActiveStepIdx(idx);
                          }}
                          data-testid={`timeline-step-${step.sequence_order}`}
                          className={`w-full rounded-xl border p-3 text-left transition ${
                            isSelected
                              ? "border-indigo-500 bg-indigo-500/10 shadow-md"
                              : "border-slate-800 bg-slate-950/60 hover:border-slate-700"
                          }`}
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div className="flex items-center gap-2">
                              <span
                                className={`rounded-md border px-2 py-0.5 font-mono text-[11px] font-semibold ${badgeStyle}`}
                              >
                                {step.step_type}
                              </span>
                              <StatusBadge value={step.status} />
                            </div>
                            <span className="font-mono text-xs text-slate-300">
                              {step.latency_ms.toFixed(1)} ms
                            </span>
                          </div>

                          {/* Proportional Latency Waterfall Bar */}
                          <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-slate-800">
                            <div
                              className="h-full rounded-full bg-indigo-500"
                              style={{ width: `${widthPct}%` }}
                            />
                          </div>
                        </button>
                      </li>
                    );
                  })}
                </ol>
              )}
            </div>

            {/* Active Step Payload Inspector + Tool Calls */}
            <div className="lg:col-span-5 space-y-4">
              {activeStep && (
                <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 space-y-3">
                  <div className="flex items-center justify-between">
                    <h3 className="text-sm font-semibold text-slate-100">
                      Step #{activeStep.sequence_order}:{" "}
                      <span className="font-mono text-indigo-300">
                        {activeStep.step_type}
                      </span>
                    </h3>
                    <span className="font-mono text-xs text-slate-400">
                      {new Date(activeStep.timestamp).toLocaleTimeString()}
                    </span>
                  </div>
                  <div>
                    <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                      Input Payload
                    </div>
                    <pre className="mt-1 max-h-40 overflow-auto rounded-lg border border-slate-800 bg-slate-950 p-2.5 font-mono text-[11px] text-slate-200">
                      {JSON.stringify(activeStep.input_payload ?? {}, null, 2)}
                    </pre>
                  </div>
                  <div>
                    <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                      Output Payload
                    </div>
                    <pre className="mt-1 max-h-40 overflow-auto rounded-lg border border-slate-800 bg-slate-950 p-2.5 font-mono text-[11px] text-slate-200">
                      {JSON.stringify(activeStep.output_payload ?? {}, null, 2)}
                    </pre>
                  </div>
                </div>
              )}

              {/* Tool Calls & Retries */}
              <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
                <div className="flex items-center gap-2 text-sm font-semibold text-slate-100">
                  <Wrench className="h-4 w-4 text-amber-400" />
                  Tool Calls & Retry Trace ({trace.tool_calls.length})
                </div>
                {trace.tool_calls.length === 0 ? (
                  <p className="mt-2 text-xs text-slate-400">No tool calls recorded.</p>
                ) : (
                  <div className="mt-3 space-y-2">
                    {trace.tool_calls.map((tc) => (
                      <div
                        key={tc.tool_call_id}
                        className="rounded-lg border border-slate-800 bg-slate-950/60 p-2.5 text-xs space-y-1"
                      >
                        <div className="flex items-center justify-between">
                          <span className="font-mono font-semibold text-slate-100">
                            {tc.tool_name}
                            {tc.expected_tool_name &&
                              tc.expected_tool_name !== tc.tool_name && (
                                <span className="ml-2 text-rose-400">
                                  (expected {tc.expected_tool_name})
                                </span>
                              )}
                          </span>
                          <div className="flex items-center gap-1.5">
                            {tc.is_retry && (
                              <span className="rounded bg-amber-500/20 px-1.5 py-0.5 text-[10px] text-amber-300">
                                Retry #{tc.attempt_number}
                              </span>
                            )}
                            <StatusBadge value={tc.status} />
                          </div>
                        </div>
                        <div className="text-[11px] text-slate-400">
                          Latency: {tc.latency_ms.toFixed(1)} ms
                          {tc.error_message && (
                            <span className="ml-2 text-rose-300">Error: {tc.error_message}</span>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </div>

          {/* Evaluator Comparison on Traced Run */}
          {comparison && comparison.evaluators.length > 0 && (
            <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
              <EvaluatorComparisonPanel
                comparison={comparison}
                onReviewMetric={(evaluationId, metricName, score) =>
                  setReviewTarget({ evaluationId, metricName, score })
                }
              />
            </div>
          )}

          {/* Persisted Evaluation Artifacts */}
          <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5 space-y-3">
            <div className="flex items-center gap-2 text-sm font-semibold text-slate-100">
              <Package className="h-4 w-4 text-emerald-400" />
              Persisted Evaluation Artifacts ({uniqueArtifacts.length})
            </div>
            {uniqueArtifacts.length === 0 ? (
              <p className="text-xs text-slate-400">
                No evaluator artifacts recorded for this trace.
              </p>
            ) : (
              <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
                {uniqueArtifacts.map((art) => (
                  <div
                    key={art.artifact_id}
                    data-testid={`trace-artifact-${art.evaluator_type}`}
                    className="rounded-lg border border-slate-800 bg-slate-950/70 p-3 text-xs space-y-2"
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-mono font-semibold text-indigo-300">
                        {art.evaluator_type}
                      </span>
                      <StatusBadge value={art.artifact_type} />
                    </div>
                    <div className="text-[11px] text-slate-400">
                      Metadata
                    </div>
                    <pre className="max-h-28 overflow-auto rounded border border-slate-800 bg-slate-900 p-2 font-mono text-[11px] text-slate-200">
                      {JSON.stringify(art.evaluator_metadata ?? {}, null, 2)}
                    </pre>
                    <div className="text-[11px] text-slate-400">
                      Raw Output
                    </div>
                    <pre className="max-h-36 overflow-auto rounded border border-slate-800 bg-slate-900 p-2 font-mono text-[11px] text-slate-200">
                      {JSON.stringify(art.raw_output ?? {}, null, 2)}
                    </pre>
                  </div>
                ))}
              </div>
            )}
          </div>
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
            setReviewBanner(
              `Human review recorded (${created.review_status}) by ${created.reviewer}.`
            );
          }}
        />
      )}
    </div>
  );
}
