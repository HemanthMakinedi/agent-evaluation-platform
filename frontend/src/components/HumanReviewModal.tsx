import { useState, type FormEvent } from "react";
import { X } from "lucide-react";
import { apiClient } from "../api/client";
import type { CreateReviewPayload, HumanReviewItem, ReviewStatus } from "../types/api";

interface HumanReviewModalProps {
  evaluationId: string;
  metricName: string;
  automatedScore: number | null;
  onClose: () => void;
  onSubmitted: (review: HumanReviewItem) => void;
}

const REVIEW_OPTIONS: ReviewStatus[] = ["Correct", "Incorrect", "Needs Review"];

export function HumanReviewModal({
  evaluationId,
  metricName,
  automatedScore,
  onClose,
  onSubmitted,
}: HumanReviewModalProps) {
  const [reviewStatus, setReviewStatus] = useState<ReviewStatus>("Correct");
  const [reviewer, setReviewer] = useState("qa_lead");
  const [humanScore, setHumanScore] = useState<string>(
    automatedScore !== null ? String(automatedScore) : ""
  );
  const [overrideReason, setOverrideReason] = useState("");
  const [reviewNotes, setReviewNotes] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      const parsedScore = humanScore.trim() === "" ? null : Number(humanScore);
      if (parsedScore !== null && (Number.isNaN(parsedScore) || parsedScore < 0 || parsedScore > 1)) {
        setError("Override score must be between 0.0 and 1.0.");
        setSubmitting(false);
        return;
      }

      const payload: CreateReviewPayload = {
        evaluation_id: evaluationId,
        review_status: reviewStatus,
        reviewer: reviewer.trim() || "reviewer",
        human_score: parsedScore,
        override_reason: overrideReason.trim() || null,
        review_notes: reviewNotes.trim() || null,
      };
      const created = await apiClient.createReview(payload);
      onSubmitted(created);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to submit review.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 p-4 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-labelledby="human-review-title"
    >
      <div className="w-full max-w-lg rounded-2xl border border-slate-700 bg-slate-900 p-6 shadow-2xl">
        <div className="flex items-start justify-between gap-3">
          <div>
            <h3 id="human-review-title" className="text-base font-semibold text-slate-100">
              Submit Human Review
            </h3>
            <p className="mt-0.5 text-xs text-slate-400">
              Metric <span className="font-mono text-slate-200">{metricName}</span> ·
              Automated score:{" "}
              <span className="font-mono text-slate-200">
                {automatedScore !== null ? automatedScore.toFixed(2) : "N/A"}
              </span>
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1 text-slate-400 hover:bg-slate-800 hover:text-slate-200"
            aria-label="Close modal"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="mt-4 space-y-4">
          <div>
            <label className="block text-xs font-medium text-slate-300">
              Verdict
            </label>
            <div className="mt-1.5 grid grid-cols-3 gap-2">
              {REVIEW_OPTIONS.map((option) => (
                <button
                  key={option}
                  type="button"
                  onClick={() => setReviewStatus(option)}
                  className={`rounded-lg border px-3 py-2 text-xs font-medium transition ${
                    reviewStatus === option
                      ? "border-indigo-500 bg-indigo-500/20 text-indigo-200"
                      : "border-slate-700 bg-slate-950 text-slate-300 hover:border-slate-600"
                  }`}
                >
                  {option}
                </button>
              ))}
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label htmlFor="hr-reviewer" className="block text-xs font-medium text-slate-300">
                Reviewer
              </label>
              <input
                id="hr-reviewer"
                type="text"
                value={reviewer}
                onChange={(e) => setReviewer(e.target.value)}
                required
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100 focus:border-indigo-500 focus:outline-none"
              />
            </div>
            <div>
              <label htmlFor="hr-score" className="block text-xs font-medium text-slate-300">
                Override Score (0.0 – 1.0)
              </label>
              <input
                id="hr-score"
                type="number"
                step="0.01"
                min="0"
                max="1"
                value={humanScore}
                onChange={(e) => setHumanScore(e.target.value)}
                placeholder="Optional override"
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100 focus:border-indigo-500 focus:outline-none"
              />
            </div>
          </div>

          <div>
            <label htmlFor="hr-reason" className="block text-xs font-medium text-slate-300">
              Override Reason
            </label>
            <input
              id="hr-reason"
              type="text"
              value={overrideReason}
              onChange={(e) => setOverrideReason(e.target.value)}
              placeholder="Explain why score or verdict was overridden..."
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100 focus:border-indigo-500 focus:outline-none"
            />
          </div>

          <div>
            <label htmlFor="hr-notes" className="block text-xs font-medium text-slate-300">
              Review Notes
            </label>
            <textarea
              id="hr-notes"
              rows={3}
              value={reviewNotes}
              onChange={(e) => setReviewNotes(e.target.value)}
              placeholder="Detailed observations on tool selection, grounding, or policy compliance..."
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100 focus:border-indigo-500 focus:outline-none"
            />
          </div>

          {error && (
            <div className="rounded-lg border border-rose-500/40 bg-rose-950/30 p-2.5 text-xs text-rose-200">
              {error}
            </div>
          )}

          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg border border-slate-700 px-3 py-2 text-xs font-medium text-slate-300 hover:bg-slate-800"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="rounded-lg bg-indigo-600 px-4 py-2 text-xs font-medium text-white hover:bg-indigo-500 disabled:opacity-50"
            >
              {submitting ? "Saving..." : "Submit Review"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
