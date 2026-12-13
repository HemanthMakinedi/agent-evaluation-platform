"""RAGAS evaluator adapter supporting offline deterministic mode and live LLM-judge mode."""

import logging
from typing import Any, Callable, Optional

from openai import AsyncOpenAI
from ragas.llms import llm_factory
from ragas.metrics.collections import (
    AnswerCorrectness,
    ContextPrecision,
    ContextRelevance,
    Faithfulness,
)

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

logger = logging.getLogger("app.evaluation.ragas")


class RagasEvaluator(BaseEvaluator):
    """Pluggable RAGAS evaluator supporting offline deterministic and live SDK modes."""

    evaluator_type = "ragas"

    def __init__(
        self,
        settings: Optional[Settings] = None,
        *,
        live_runner: Optional[Callable[[EvaluationContext, Settings], Any]] = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._live_runner = live_runner

    async def evaluate(self, context: EvaluationContext) -> list[EvaluationResult]:
        """Execute all 4 RAGAS metrics in configured mock or live mode."""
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

        # 1. Faithfulness
        if ctx.retrieved_contexts:
            grounding_ref = context_text
        else:
            grounding_ref = "\n".join(part for part in (context_text, expected) if part) or ctx.task
        faith_score = token_precision(grounding_ref, answer) if answer.strip() else 0.0
        ref_nums = extract_numbers(grounding_ref)
        ans_nums = extract_numbers(answer)
        unsupported_nums = sorted(ans_nums - ref_nums) if grounding_ref else []
        if unsupported_nums:
            faith_score = round(max(0.0, faith_score - 0.3), 4)
        faith_status, faith_match = score_to_status_and_match(
            faith_score,
            pass_threshold=ctx.pass_threshold,
            partial_threshold=ctx.partial_threshold,
        )
        faith_hallucinations: list[HallucinationDraft] = []
        if unsupported_nums or faith_score < ctx.partial_threshold:
            faith_hallucinations.append(
                HallucinationDraft(
                    category=HallucinationCategory.UNSUPPORTED_CLAIM,
                    severity=(
                        HallucinationSeverity.HIGH
                        if unsupported_nums
                        else HallucinationSeverity.MEDIUM
                    ),
                    explanation=(
                        f"RAGAS offline faithfulness detected ungrounded numeric claims: {unsupported_nums}."
                        if unsupported_nums
                        else f"RAGAS offline faithfulness score {faith_score:.2f} below partial threshold."
                    ),
                )
            )

        # 2. Context Relevance
        if contexts:
            rel_scores = [token_f1(ctx.task, c) for c in contexts]
            ctx_rel_score = round(sum(rel_scores) / len(rel_scores), 4)
        else:
            ctx_rel_score = 0.65 if answer.strip() else 0.25
        ctx_rel_status, ctx_rel_match = score_to_status_and_match(
            ctx_rel_score,
            pass_threshold=ctx.pass_threshold,
            partial_threshold=ctx.partial_threshold,
        )

        # 3. Answer Correctness
        if expected:
            ans_f1 = token_f1(expected, answer) if answer.strip() else 0.0
            exp_nums = extract_numbers(expected)
            if exp_nums and exp_nums != ans_nums:
                ans_f1 = round(max(0.0, ans_f1 - 0.25), 4)
            correctness_score = ans_f1
        else:
            correctness_score = token_recall(ctx.task, answer) if answer.strip() else 0.0
        corr_status, corr_match = score_to_status_and_match(
            correctness_score,
            pass_threshold=ctx.pass_threshold,
            partial_threshold=ctx.partial_threshold,
        )

        # 4. Context Precision
        if contexts:
            target = f"{ctx.task} {expected}".strip()
            helpful = sum(1 for c in contexts if token_recall(target, c) >= 0.2)
            ctx_prec_score = round(helpful / len(contexts), 4)
        else:
            ctx_prec_score = 0.7 if expected and token_recall(expected, answer) >= 0.7 else 0.3
        prec_status, prec_match = score_to_status_and_match(
            ctx_prec_score,
            pass_threshold=ctx.pass_threshold,
            partial_threshold=ctx.partial_threshold,
        )

        return [
            EvaluationResult(
                metric_name="ragas_faithfulness",
                score=faith_score,
                status=faith_status,
                explanation=f"[RAGAS:mock] Faithfulness={faith_score:.2f}.",
                metadata={
                    "sdk": "ragas",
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
                metric_name="ragas_context_relevance",
                score=ctx_rel_score,
                status=ctx_rel_status,
                explanation=f"[RAGAS:mock] Context Relevance={ctx_rel_score:.2f}.",
                metadata={
                    "sdk": "ragas",
                    "mode": "mock",
                    "metric_label": "Context Relevance",
                    "context_count": len(contexts),
                },
                expected_value=ctx.task,
                actual_value=contexts,
                confidence_score=0.86,
                match_classification=ctx_rel_match,
            ),
            EvaluationResult(
                metric_name="ragas_answer_correctness",
                score=correctness_score,
                status=corr_status,
                explanation=f"[RAGAS:mock] Answer Correctness={correctness_score:.2f}.",
                metadata={
                    "sdk": "ragas",
                    "mode": "mock",
                    "metric_label": "Answer Correctness",
                },
                expected_value=expected or ctx.task,
                actual_value=answer,
                confidence_score=0.9,
                match_classification=corr_match,
            ),
            EvaluationResult(
                metric_name="ragas_context_precision",
                score=ctx_prec_score,
                status=prec_status,
                explanation=f"[RAGAS:mock] Context Precision={ctx_prec_score:.2f}.",
                metadata={
                    "sdk": "ragas",
                    "mode": "mock",
                    "metric_label": "Context Precision",
                    "context_count": len(contexts),
                },
                expected_value=expected or ctx.task,
                actual_value=contexts,
                confidence_score=0.85,
                match_classification=prec_match,
            ),
        ]

    async def _evaluate_live(self, ctx: EvaluationContext) -> list[EvaluationResult]:
        if not self._settings.eval_llm_api_key:
            raise RuntimeError(
                "RAGAS live mode requires EVAL_LLM_API_KEY to be configured."
            )

        contexts = self._effective_contexts(ctx) or [ctx.expected_answer or ctx.task]
        answer = ctx.actual_answer or ""
        reference = ctx.expected_answer or ctx.task

        client = AsyncOpenAI(
            api_key=self._settings.eval_llm_api_key,
            base_url=self._settings.eval_llm_base_url,
        )
        llm = llm_factory(self._settings.eval_llm_model, client=client)

        calls = [
            (
                "ragas_faithfulness",
                "Faithfulness",
                Faithfulness(llm=llm).ascore(
                    user_input=ctx.task,
                    response=answer,
                    retrieved_contexts=contexts,
                ),
                grounding := joined_contexts(contexts),
                answer,
            ),
            (
                "ragas_context_relevance",
                "Context Relevance",
                ContextRelevance(llm=llm).ascore(
                    user_input=ctx.task,
                    retrieved_contexts=contexts,
                ),
                ctx.task,
                contexts,
            ),
            (
                "ragas_answer_correctness",
                "Answer Correctness",
                AnswerCorrectness(llm=llm).ascore(
                    user_input=ctx.task,
                    response=answer,
                    reference=reference,
                ),
                reference,
                answer,
            ),
            (
                "ragas_context_precision",
                "Context Precision",
                ContextPrecision(llm=llm).ascore(
                    user_input=ctx.task,
                    reference=reference,
                    retrieved_contexts=contexts,
                ),
                reference,
                contexts,
            ),
        ]
        _ = grounding

        results: list[EvaluationResult] = []
        for metric_name, label, coro, exp_val, act_val in calls:
            metric_res = await coro
            score_val = float(metric_res.value if metric_res.value is not None else 0.0)
            score_val = round(max(0.0, min(1.0, score_val)), 4)
            reason = getattr(metric_res, "reason", None) or label
            status, match_cls = score_to_status_and_match(
                score_val,
                pass_threshold=ctx.pass_threshold,
                partial_threshold=ctx.partial_threshold,
            )
            hallucinations: list[HallucinationDraft] = []
            if metric_name == "ragas_faithfulness" and score_val < ctx.partial_threshold:
                hallucinations.append(
                    HallucinationDraft(
                        category=HallucinationCategory.UNSUPPORTED_CLAIM,
                        severity=HallucinationSeverity.MEDIUM,
                        explanation=f"RAGAS live faithfulness={score_val:.2f}: {reason}",
                    )
                )

            results.append(
                EvaluationResult(
                    metric_name=metric_name,
                    score=score_val,
                    status=status,
                    explanation=f"[RAGAS:live] {reason}",
                    metadata={
                        "sdk": "ragas",
                        "mode": "live",
                        "metric_label": label,
                        "reason": reason,
                        "model": self._settings.eval_llm_model,
                    },
                    expected_value=exp_val,
                    actual_value=act_val,
                    confidence_score=0.95,
                    match_classification=match_cls,
                    hallucinations=hallucinations,
                )
            )
        return results
