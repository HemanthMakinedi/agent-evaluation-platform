import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { RunEvaluatorComparisonResponse } from "../types/api";
import { StatusBadge } from "./StatusBadge";

const EVALUATOR_LABELS: Record<string, string> = {
  rule_based: "RuleBased",
  deepeval: "DeepEval",
  ragas: "RAGAS",
};

const EVALUATOR_ACCENTS: Record<string, string> = {
  rule_based: "border-indigo-500/40 bg-indigo-500/5",
  deepeval: "border-emerald-500/40 bg-emerald-500/5",
  ragas: "border-amber-500/40 bg-amber-500/5",
};

interface EvaluatorComparisonPanelProps {
  comparison: RunEvaluatorComparisonResponse;
  onReviewMetric?: (evaluationId: string, metricName: string, score: number | null) => void;
}

export function EvaluatorComparisonPanel({
  comparison,
  onReviewMetric,
}: EvaluatorComparisonPanelProps) {
  const chartData = comparison.evaluators.map((group) => ({
    evaluator: EVALUATOR_LABELS[group.evaluator_type] ?? group.evaluator_type,
    averageScore:
      group.average_score !== null ? Number((group.average_score * 100).toFixed(1)) : 0,
    passed: group.passed_count,
    failed: group.failed_count,
  }));

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold text-slate-100">
            Side-by-Side Evaluator Comparison (RuleBased vs DeepEval vs RAGAS)
          </h3>
          <p className="text-xs text-slate-400">
            Run {comparison.run_id} · Spread across evaluators:{" "}
            <span className="font-mono text-slate-200">
              {comparison.score_spread !== null
                ? comparison.score_spread.toFixed(4)
                : "N/A"}
            </span>
          </p>
        </div>
      </div>

      {/* 3-Column Side-by-Side Cards */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        {comparison.evaluators.map((group) => {
          const title = EVALUATOR_LABELS[group.evaluator_type] ?? group.evaluator_type;
          const accent =
            EVALUATOR_ACCENTS[group.evaluator_type] ??
            "border-slate-700 bg-slate-900/60";
          return (
            <div
              key={group.evaluator_type}
              data-testid={`evaluator-column-${group.evaluator_type}`}
              className={`flex flex-col rounded-xl border p-4 ${accent}`}
            >
              <div className="flex items-center justify-between border-b border-slate-800/80 pb-3">
                <div>
                  <div className="text-sm font-semibold text-slate-100">{title}</div>
                  <div className="text-xs text-slate-400">
                    {group.metrics.length} metrics · {group.artifact_count} artifact(s)
                  </div>
                </div>
                <div className="text-right">
                  <div className="text-xl font-bold text-slate-100">
                    {group.average_score !== null
                      ? `${(group.average_score * 100).toFixed(1)}%`
                      : "N/A"}
                  </div>
                  <div className="text-[11px] text-slate-400">avg score</div>
                </div>
              </div>

              <div className="mt-3 flex flex-wrap gap-2 text-xs">
                <span className="rounded bg-emerald-500/15 px-2 py-0.5 text-emerald-300">
                  Pass: {group.passed_count}
                </span>
                <span className="rounded bg-amber-500/15 px-2 py-0.5 text-amber-300">
                  Partial: {group.partial_count}
                </span>
                <span className="rounded bg-rose-500/15 px-2 py-0.5 text-rose-300">
                  Fail: {group.failed_count}
                </span>
                <span className="rounded bg-slate-800 px-2 py-0.5 text-slate-300">
                  Hallucinations: {group.hallucination_count}
                </span>
              </div>

              <div className="mt-3 space-y-2">
                {group.metrics.map((metric) => (
                  <div
                    key={metric.evaluation_id}
                    className="rounded-lg border border-slate-800/80 bg-slate-950/60 p-2.5 text-xs"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono font-medium text-slate-200">
                        {metric.metric_name}
                      </span>
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-slate-100">
                          {metric.score !== null ? metric.score.toFixed(2) : "ERR"}
                        </span>
                        <StatusBadge value={metric.status} />
                      </div>
                    </div>
                    <p className="mt-1 line-clamp-2 text-[11px] text-slate-400">
                      {metric.explanation}
                    </p>
                    {onReviewMetric && (
                      <div className="mt-2 flex justify-end">
                        <button
                          type="button"
                          onClick={() =>
                            onReviewMetric(
                              metric.evaluation_id,
                              metric.metric_name,
                              metric.score
                            )
                          }
                          className="text-[11px] font-medium text-indigo-400 hover:text-indigo-300"
                        >
                          Human Review
                        </button>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </div>
          );
        })}
      </div>

      {/* Comparative Score Bar Chart */}
      {chartData.length > 0 && (
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <h4 className="mb-3 text-xs font-semibold uppercase tracking-wider text-slate-400">
            Evaluator Average Score Comparison (%)
          </h4>
          <div className="h-52 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="evaluator" stroke="#94a3b8" fontSize={12} />
                <YAxis domain={[0, 100]} stroke="#94a3b8" fontSize={12} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#0f172a",
                    borderColor: "#334155",
                    borderRadius: "8px",
                    fontSize: "12px",
                  }}
                />
                <Bar dataKey="averageScore" name="Average Score %" fill="#6366f1" radius={[6, 6, 0, 0]} isAnimationActive={false} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      )}
    </div>
  );
}
