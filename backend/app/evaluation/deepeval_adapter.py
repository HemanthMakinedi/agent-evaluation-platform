"""DeepEval evaluator adapter supporting offline deterministic mode and live LLM-judge mode."""

import logging
from typing import Any, Callable, Optional

from deepeval.metrics import (
    AnswerRelevancyMetric,
    ContextualPrecisionMetric,
    ContextualRecallMetric,
    FaithfulnessMetric,
    HallucinationMetric,
)
from deepeval.models import OpenAIModel
from deepeval.test_case import LLMTestCase

from app.core.config import Settings, get_settings
from app.evaluation.base import (
    BaseEvaluator,
    EvaluationContext,
    EvaluationResult,
    HallucinationDraft,
    score_to_status_and_match,
)
from app.evaluation.scoring_utils import (
    extract_numbers,
    joined_contexts,
    resolve_evaluator_mode,
    token_f1,
    token_precision,
    token_recall,
)
from app.models.enums import HallucinationCategory, HallucinationSeverity

logger = logging.getLogger("app.evaluation.deepeval")


class DeepEvalEvaluator(BaseEvaluator):
    """Pluggable DeepEval evaluator with deterministic offline mock and live SDK modes."""

    evaluator_type = "deepeval"

    def __init__(
        self,
        settings: Optional[Settings] = None,
        *,
        live_runner: Optional[Callable[[EvaluationContext, Settings], Any]] = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._live_runner = live_runner

    async def evaluate(self, context: EvaluationContext) -> list[EvaluationResult]:
        """Execute all 5 DeepEval metrics in configured mock or live mode."""
        mode = resolve_evaluator_mode(
            self._settings.evaluator_mode,
            context.config_payload,
        )
        if mode == "live":
            if self._live_runner is not None:
                return await self._live_runner(context, self._settings)
            return await self._evaluate_live(context)
        return self._evaluate_offline(context)

    def _effective_contexts(self, ctx: EvaluationContext) -> list[str]:
        contexts = [c for c in ctx.retrieved_contexts if c and c.strip()]
        if not contexts:
            for tc in ctx.tool_calls:
                if tc.response_payload:
                    contexts.append(str(tc.response_payload))
        return contexts

    def _evaluate_offline(self, ctx: EvaluationContext) -> list[EvaluationResult]:
        contexts = self._effective_contexts(ctx)
        context_text = joined_contexts(contexts)
        answer = ctx.actual_answer or ""
        expected = ctx.expected_answer or ""

        # 1. Answer Relevancy
        task_overlap = token_recall(ctx.task, answer)
        expected_overlap = token_f1(expected, answer) if expected else task_overlap
        relevancy_score = round(min(1.0, (0.65 * task_overlap) + (0.35 * expected_overlap)), 4)
        if not answer.strip():
            relevancy_score = 0.0
        rel_status, rel_match = score_to_status_and_match(
            relevancy_score,
            pass_threshold=ctx.pass_threshold,
            partial_threshold=ctx.partial_threshold,
        )

        # 2. Faithfulness (groundedness of answer against retrieved/tool context)
        if ctx.retrieved_contexts:
            grounding_ref = context_text
        else:
            grounding_ref = "\n".join(part for part in (context_text, expected) if part) or ctx.task
        faithfulness_score = token_precision(grounding_ref, answer) if answer.strip() else 0.0
        ref_nums = extract_numbers(grounding_ref)
        ans_nums = extract_numbers(answer)
        unsupported_nums = sorted(ans_nums - ref_nums) if grounding_ref else []
        if unsupported_nums:
            faithfulness_score = round(max(0.0, faithfulness_score - 0.35), 4)
        faith_status, faith_match = score_to_status_and_match(
            faithfulness_score,
            pass_threshold=ctx.pass_threshold,
            partial_threshold=ctx.partial_threshold,
        )
        faith_hallucinations: list[HallucinationDraft] = []
        if unsupported_nums or faithfulness_score < ctx.partial_threshold:
            faith_hallucinations.append(
                HallucinationDraft(
                    category=HallucinationCategory.UNSUPPORTED_CLAIM,
                    severity=(
                        HallucinationSeverity.HIGH
                        if unsupported_nums
                        else HallucinationSeverity.MEDIUM
                    ),
                    explanation=(
                        f"DeepEval offline faithfulness flagged ungrounded numeric values: {unsupported_nums}."
                        if unsupported_nums
                        else f"DeepEval offline faithfulness score {faithfulness_score:.2f} below partial threshold."
                    ),
                )
            )

        # 3. Hallucination (normalized so 1.0 = zero hallucination, 0.0 = total hallucination)
        ungrounded_ratio = round(1.0 - faithfulness_score, 4)
        hallucination_quality = round(max(0.0, min(1.0, 1.0 - ungrounded_ratio)), 4)
        hall_status, hall_match = score_to_status_and_match(
            hallucination_quality,
            pass_threshold=ctx.pass_threshold,
            partial_threshold=ctx.partial_threshold,
        )
        hall_findings: list[HallucinationDraft] = []
        if ungrounded_ratio > (1.0 - ctx.pass_threshold):
            category = (
                HallucinationCategory.FACTUAL_ERROR
                if unsupported_nums
                else HallucinationCategory.UNSUPPORTED_CLAIM
            )
            hall_findings.append(
                HallucinationDraft(
                    category=category,
                    severity=(
                        HallucinationSeverity.HIGH
                        if ungrounded_ratio >= 0.55
                        else HallucinationSeverity.MEDIUM
                    ),
                    explanation=(
                        f"DeepEval offline hallucination ratio={ungrounded_ratio:.2f} "
                        f"(quality={hallucination_quality:.2f})."
                    ),
                )
            )

        # 4. Context Precision
        if not contexts:
            precision_score = 0.7 if expected and token_recall(expected, answer) >= 0.7 else 0.3
        else:
            rank_scores: list[float] = []
            target = f"{ctx.task} {expected}".strip()
            for idx, item in enumerate(contexts, start=1):
                item_rel = token_f1(target, item)
                rank_scores.append(item_rel / (1.0 + 0.1 * (idx - 1)))
            precision_score = round(min(1.0, max(rank_scores) if rank_scores else 0.0), 4)
        prec_status, prec_match = score_to_status_and_match(
            precision_score,
            pass_threshold=ctx.pass_threshold,
            partial_threshold=ctx.partial_threshold,
        )

        # 5. Context Recall
        if expected and contexts:
            recall_score = token_recall(expected, context_text)
        elif expected:
            recall_score = round(0.5 * token_recall(expected, answer), 4)
        elif contexts:
            recall_score = token_recall(ctx.task, context_text)
        else:
            recall_score = 0.5
        rec_status, rec_match = score_to_status_and_match(
            recall_score,
            pass_threshold=ctx.pass_threshold,
            partial_threshold=ctx.partial_threshold,
        )

        return [
            EvaluationResult(
                metric_name="deepeval_answer_relevancy",
                score=relevancy_score,
                status=rel_status,
                explanation=f"[DeepEval:mock] Answer Relevancy={relevancy_score:.2f}.",
                metadata={
                    "sdk": "deepeval",
                    "mode": "mock",
                    "metric_label": "Answer Relevancy",
                    "task_overlap": task_overlap,
                },
                expected_value=ctx.task,
                actual_value=answer,
                confidence_score=0.9,
                match_classification=rel_match,
            ),
            EvaluationResult(
                metric_name="deepeval_faithfulness",
                score=faithfulness_score,
                status=faith_status,
                explanation=f"[DeepEval:mock] Faithfulness={faithfulness_score:.2f}.",
                metadata={
                    "sdk": "deepeval",
                    "mode": "mock",
                    "metric_label": "Faithfulness",
                    "context_count": len(contexts),
                    "unsupported_numbers": unsupported_nums,
                },
                expected_value=grounding_ref,
                actual_value=answer,
                confidence_score=0.9,
                match_classification=faith_match,
                hallucinations=faith_hallucinations,
            ),
            EvaluationResult(
                metric_name="deepeval_hallucination",
                score=hallucination_quality,
                status=hall_status,
                explanation=(
                    f"[DeepEval:mock] Hallucination ratio={ungrounded_ratio:.2f} "
                    f"(normalized score={hallucination_quality:.2f})."
                ),
                metadata={
                    "sdk": "deepeval",
                    "mode": "mock",
                    "metric_label": "Hallucination",
                    "hallucination_ratio": ungrounded_ratio,
                },
                expected_value="0.0 hallucination ratio",
                actual_value=f"{ungrounded_ratio:.4f}",
                confidence_score=0.88,
                match_classification=hall_match,
                hallucinations=hall_findings,
            ),
            EvaluationResult(
                metric_name="deepeval_context_precision",
                score=precision_score,
                status=prec_status,
                explanation=f"[DeepEval:mock] Context Precision={precision_score:.2f}.",
                metadata={
                    "sdk": "deepeval",
                    "mode": "mock",
                    "metric_label": "Context Precision",
                    "context_count": len(contexts),
                },
                expected_value=expected or ctx.task,
                actual_value=contexts,
                confidence_score=0.85,
                match_classification=prec_match,
            ),
            EvaluationResult(
                metric_name="deepeval_context_recall",
                score=recall_score,
                status=rec_status,
                explanation=f"[DeepEval:mock] Context Recall={recall_score:.2f}.",
                metadata={
                    "sdk": "deepeval",
                    "mode": "mock",
                    "metric_label": "Context Recall",
                    "context_count": len(contexts),
                },
                expected_value=expected or ctx.task,
                actual_value=contexts,
                confidence_score=0.85,
                match_classification=rec_match,
            ),
        ]

    async def _evaluate_live(self, ctx: EvaluationContext) -> list[EvaluationResult]:
        if not self._settings.eval_llm_api_key:
            raise RuntimeError(
                "DeepEval live mode requires EVAL_LLM_API_KEY to be configured."
            )

        contexts = self._effective_contexts(ctx)
        test_case = LLMTestCase(
            input=ctx.task,
            actual_output=ctx.actual_answer or "",
            expected_output=ctx.expected_answer or "",
            context=contexts or [ctx.expected_answer or ctx.task],
            retrieval_context=contexts or [ctx.expected_answer or ctx.task],
        )
        judge = OpenAIModel(
            model=self._settings.eval_llm_model,
            api_key=self._settings.eval_llm_api_key,
            base_url=self._settings.eval_llm_base_url,
        )

        metric_specs = [
            (
                "deepeval_answer_relevancy",
                "Answer Relevancy",
                AnswerRelevancyMetric(threshold=ctx.pass_threshold, model=judge, async_mode=True),
                False,
            ),
            (
                "deepeval_faithfulness",
                "Faithfulness",
                FaithfulnessMetric(threshold=ctx.pass_threshold, model=judge, async_mode=True),
                False,
            ),
            (
                "deepeval_hallucination",
                "Hallucination",
                HallucinationMetric(threshold=1.0 - ctx.pass_threshold, model=judge, async_mode=True),
                True,
            ),
            (
                "deepeval_context_precision",
                "Context Precision",
                ContextualPrecisionMetric(threshold=ctx.pass_threshold, model=judge, async_mode=True),
                False,
            ),
            (
                "deepeval_context_recall",
                "Context Recall",
                ContextualRecallMetric(threshold=ctx.pass_threshold, model=judge, async_mode=True),
                False,
            ),
        ]

        results: list[EvaluationResult] = []
        for metric_name, label, metric, invert_score in metric_specs:
            await metric.a_measure(test_case)
            raw_score = float(metric.score if metric.score is not None else 0.0)
            normalized = round(
                max(0.0, min(1.0, 1.0 - raw_score if invert_score else raw_score)),
                4,
            )
            status, match_cls = score_to_status_and_match(
                normalized,
                pass_threshold=ctx.pass_threshold,
                partial_threshold=ctx.partial_threshold,
            )
            hallucinations: list[HallucinationDraft] = []
            if invert_score and raw_score > (1.0 - ctx.pass_threshold):
                hallucinations.append(
                    HallucinationDraft(
                        category=HallucinationCategory.UNSUPPORTED_CLAIM,
                        severity=(
                            HallucinationSeverity.HIGH
                            if raw_score >= 0.55
                            else HallucinationSeverity.MEDIUM
                        ),
                        explanation=str(
                            getattr(metric, "reason", None)
                            or f"DeepEval live hallucination score={raw_score:.2f}."
                        ),
                    )
                )

            results.append(
                EvaluationResult(
                    metric_name=metric_name,
                    score=normalized,
                    status=status,
                    explanation=f"[DeepEval:live] {getattr(metric, 'reason', None) or label}",
                    metadata={
                        "sdk": "deepeval",
                        "mode": "live",
                        "metric_label": label,
                        "raw_score": raw_score,
                        "success": bool(getattr(metric, "success", False)),
                        "model": self._settings.eval_llm_model,
                    },
                    expected_value=ctx.expected_answer or ctx.task,
                    actual_value=ctx.actual_answer,
                    confidence_score=0.95,
                    match_classification=match_cls,
                    hallucinations=hallucinations,
                )
            )
        return results
