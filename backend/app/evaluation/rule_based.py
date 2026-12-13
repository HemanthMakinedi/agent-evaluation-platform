"""Deterministic rule-based evaluator covering the full agent execution lifecycle."""

import re
from typing import Any

from app.evaluation.base import (
    BaseEvaluator,
    EvaluationContext,
    EvaluationResult,
    HallucinationDraft,
    score_to_status_and_match,
)
from app.models.enums import (
    EvaluationStatus,
    HallucinationCategory,
    HallucinationSeverity,
    MatchClassification,
)

_STOPWORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "for",
        "from",
        "in",
        "is",
        "it",
        "of",
        "on",
        "or",
        "that",
        "the",
        "to",
        "was",
        "what",
        "which",
        "with",
    }
)


def _tokenize(text: str | None) -> list[str]:
    if not text:
        return []
    return re.findall(r"[a-z0-9]+", text.lower())


def _content_tokens(text: str | None) -> set[str]:
    return {tok for tok in _tokenize(text) if tok not in _STOPWORDS}


def _extract_numbers(text: str | None) -> set[str]:
    if not text:
        return set()
    return set(re.findall(r"\b\d+(?:\.\d+)?\b", text))


class RuleBasedEvaluator(BaseEvaluator):
    """Deterministic lifecycle evaluator across intent, tools, retries, answers, and hallucinations."""

    evaluator_type = "rule_based"

    async def evaluate(self, context: EvaluationContext) -> list[EvaluationResult]:
        """Run all 8 deterministic rule-based lifecycle metrics."""
        return [
            self._eval_intent_match(context),
            self._eval_tool_selection(context),
            self._eval_tool_argument_match(context),
            self._eval_tool_execution_success(context),
            self._eval_retry_effectiveness(context),
            self._eval_answer_accuracy(context),
            self._eval_answer_relevance(context),
            self._eval_answer_completeness(context),
        ]

    def _eval_intent_match(self, ctx: EvaluationContext) -> EvaluationResult:
        exp = ctx.expected_intent
        act = ctx.actual_intent
        hallucinations: list[HallucinationDraft] = []

        if exp is None:
            score = 1.0 if act else 0.5
            status, match_cls = score_to_status_and_match(
                score,
                pass_threshold=ctx.pass_threshold,
                partial_threshold=ctx.partial_threshold,
            )
            return EvaluationResult(
                metric_name="intent_match",
                score=score,
                status=status,
                explanation="No expected_intent provided; recorded observed intent.",
                metadata={"rule": "unsupervised_intent_presence"},
                expected_value=exp,
                actual_value=act,
                confidence_score=0.5,
                match_classification=match_cls,
            )

        if not act:
            hallucinations.append(
                HallucinationDraft(
                    category=HallucinationCategory.REASONING_FAILURE,
                    severity=HallucinationSeverity.HIGH,
                    explanation=f"Agent failed to identify expected intent '{exp}'.",
                )
            )
            return EvaluationResult(
                metric_name="intent_match",
                score=0.0,
                status=EvaluationStatus.FAIL,
                explanation=f"Expected intent '{exp}', but actual_intent was missing.",
                metadata={"rule": "intent_exact_or_overlap"},
                expected_value=exp,
                actual_value=act,
                confidence_score=0.95,
                match_classification=MatchClassification.MISMATCH,
                hallucinations=hallucinations,
            )

        if exp.strip().lower() == act.strip().lower():
            score = 1.0
            explanation = f"Intent matched expected '{exp}'."
        else:
            exp_toks = _content_tokens(exp)
            act_toks = _content_tokens(act)
            union = exp_toks | act_toks
            score = round(len(exp_toks & act_toks) / len(union), 4) if union else 0.0
            explanation = f"Expected intent '{exp}', observed '{act}' (overlap score {score})."
            if score < ctx.partial_threshold:
                hallucinations.append(
                    HallucinationDraft(
                        category=HallucinationCategory.REASONING_FAILURE,
                        severity=HallucinationSeverity.MEDIUM,
                        explanation=explanation,
                    )
                )

        status, match_cls = score_to_status_and_match(
            score,
            pass_threshold=ctx.pass_threshold,
            partial_threshold=ctx.partial_threshold,
        )
        return EvaluationResult(
            metric_name="intent_match",
            score=score,
            status=status,
            explanation=explanation,
            metadata={"rule": "intent_exact_or_overlap"},
            expected_value=exp,
            actual_value=act,
            confidence_score=0.95,
            match_classification=match_cls,
            hallucinations=hallucinations,
        )

    def _eval_tool_selection(self, ctx: EvaluationContext) -> EvaluationResult:
        exp = ctx.expected_tool
        act = ctx.actual_tool or (ctx.tool_calls[0].tool_name if ctx.tool_calls else None)
        hallucinations: list[HallucinationDraft] = []

        if exp is None:
            score = 1.0
            explanation = "No expected_tool specified; no tool selection violation."
            confidence = 0.6
        elif act is None:
            score = 0.0
            explanation = f"Expected tool '{exp}', but no tool was selected."
            confidence = 1.0
            hallucinations.append(
                HallucinationDraft(
                    category=HallucinationCategory.TOOL_MISUSE,
                    severity=HallucinationSeverity.HIGH,
                    explanation=explanation,
                )
            )
        elif exp.strip().lower() == act.strip().lower():
            score = 1.0
            explanation = f"Correctly selected tool '{act}'."
            confidence = 1.0
        else:
            score = 0.0
            explanation = f"Expected tool '{exp}', but agent selected '{act}'."
            confidence = 1.0
            hallucinations.append(
                HallucinationDraft(
                    category=HallucinationCategory.TOOL_MISUSE,
                    severity=HallucinationSeverity.HIGH,
                    explanation=explanation,
                )
            )

        status, match_cls = score_to_status_and_match(
            score,
            pass_threshold=ctx.pass_threshold,
            partial_threshold=ctx.partial_threshold,
        )
        return EvaluationResult(
            metric_name="tool_selection",
            score=score,
            status=status,
            explanation=explanation,
            metadata={"rule": "exact_tool_name"},
            expected_value=exp,
            actual_value=act,
            confidence_score=confidence,
            match_classification=match_cls,
            hallucinations=hallucinations,
        )

    def _eval_tool_argument_match(self, ctx: EvaluationContext) -> EvaluationResult:
        exp = ctx.expected_arguments
        act = ctx.actual_arguments or (
            ctx.tool_calls[-1].arguments if ctx.tool_calls else None
        )
        hallucinations: list[HallucinationDraft] = []

        if exp is None:
            score = 1.0
            explanation = "No expected_arguments specified."
            confidence = 0.6
        elif not exp:
            score = 1.0 if not act else 0.5
            explanation = "Expected empty arguments."
            confidence = 0.9
        elif not isinstance(act, dict) or not act:
            score = 0.0
            explanation = f"Expected arguments {exp}, but actual arguments were empty or missing."
            confidence = 1.0
            hallucinations.append(
                HallucinationDraft(
                    category=HallucinationCategory.TOOL_MISUSE,
                    severity=HallucinationSeverity.HIGH,
                    explanation=explanation,
                )
            )
        else:
            matched = 0
            total_keys = len(exp)
            mismatched_keys: list[str] = []
            for key, exp_val in exp.items():
                if key in act and self._values_equal(exp_val, act[key]):
                    matched += 1
                else:
                    mismatched_keys.append(key)
            extra_keys = [k for k in act.keys() if k not in exp]
            penalty = 0.1 * len(extra_keys)
            score = max(0.0, round((matched / total_keys) - penalty, 4))
            confidence = 0.98
            if score == 1.0:
                explanation = f"All {total_keys} expected tool arguments matched."
            else:
                explanation = (
                    f"Matched {matched}/{total_keys} expected arguments"
                    + (f"; mismatched keys: {mismatched_keys}" if mismatched_keys else "")
                    + (f"; unexpected keys: {extra_keys}" if extra_keys else "")
                    + "."
                )
                if score < ctx.pass_threshold:
                    hallucinations.append(
                        HallucinationDraft(
                            category=HallucinationCategory.TOOL_MISUSE,
                            severity=(
                                HallucinationSeverity.HIGH
                                if score < ctx.partial_threshold
                                else HallucinationSeverity.MEDIUM
                            ),
                            explanation=explanation,
                        )
                    )

        status, match_cls = score_to_status_and_match(
            score,
            pass_threshold=ctx.pass_threshold,
            partial_threshold=ctx.partial_threshold,
        )
        return EvaluationResult(
            metric_name="tool_argument_match",
            score=score,
            status=status,
            explanation=explanation,
            metadata={"rule": "argument_key_value_match"},
            expected_value=exp,
            actual_value=act,
            confidence_score=confidence,
            match_classification=match_cls,
            hallucinations=hallucinations,
        )

    def _eval_tool_execution_success(self, ctx: EvaluationContext) -> EvaluationResult:
        if not ctx.tool_calls:
            score = 1.0 if ctx.status == "completed" else 0.0
            status, match_cls = score_to_status_and_match(
                score,
                pass_threshold=ctx.pass_threshold,
                partial_threshold=ctx.partial_threshold,
            )
            return EvaluationResult(
                metric_name="tool_execution_success",
                score=score,
                status=status,
                explanation="No tool calls recorded for this run.",
                metadata={"tool_call_count": 0},
                expected_value="success",
                actual_value=ctx.status,
                confidence_score=0.7,
                match_classification=match_cls,
            )

        statuses = [tc.status for tc in ctx.tool_calls]
        latencies = [tc.latency_ms for tc in ctx.tool_calls]
        ok_count = sum(1 for s in statuses if s in {"success", "retry_recovered"})
        final_ok = statuses[-1] in {"success", "retry_recovered"}

        if ok_count == len(statuses):
            score = 1.0
        elif final_ok:
            score = round(max(ctx.partial_threshold, ok_count / len(statuses)), 4)
        else:
            score = round(ok_count / len(statuses), 4)

        status, match_cls = score_to_status_and_match(
            score,
            pass_threshold=ctx.pass_threshold,
            partial_threshold=ctx.partial_threshold,
        )
        return EvaluationResult(
            metric_name="tool_execution_success",
            score=score,
            status=status,
            explanation=(
                f"{ok_count}/{len(statuses)} tool call(s) succeeded or recovered; "
                f"final status '{statuses[-1]}'."
            ),
            metadata={
                "tool_call_count": len(statuses),
                "statuses": statuses,
                "avg_tool_latency_ms": round(sum(latencies) / len(latencies), 3),
                "max_tool_latency_ms": round(max(latencies), 3),
            },
            expected_value="success",
            actual_value=statuses[-1],
            confidence_score=1.0,
            match_classification=match_cls,
        )

    def _eval_retry_effectiveness(self, ctx: EvaluationContext) -> EvaluationResult:
        retry_calls = [tc for tc in ctx.tool_calls if tc.is_retry]
        retry_count = max(ctx.retry_count, len(retry_calls))
        final_tool_recovered = any(tc.status == "retry_recovered" for tc in ctx.tool_calls)
        succeeded = (
            ctx.retry_succeeded
            if ctx.retry_succeeded is not None
            else (final_tool_recovered or ctx.status == "completed")
        )

        if retry_count == 0:
            if ctx.status == "completed":
                score = 1.0
                explanation = "No retries were needed; initial execution succeeded."
            else:
                score = 0.0
                explanation = f"Run ended with status '{ctx.status}' without retry recovery."
        else:
            if succeeded:
                score = 1.0
                explanation = f"Retry succeeded after {retry_count} retry attempt(s)."
            else:
                score = 0.0
                explanation = f"Retry failed to recover after {retry_count} retry attempt(s)."

        status, match_cls = score_to_status_and_match(
            score,
            pass_threshold=ctx.pass_threshold,
            partial_threshold=ctx.partial_threshold,
        )
        return EvaluationResult(
            metric_name="retry_effectiveness",
            score=score,
            status=status,
            explanation=explanation,
            metadata={"retry_count": retry_count, "retry_succeeded": succeeded},
            expected_value={"retry_recovered": True},
            actual_value={"retry_count": retry_count, "retry_succeeded": succeeded},
            confidence_score=0.95,
            match_classification=match_cls,
        )

    def _eval_answer_accuracy(self, ctx: EvaluationContext) -> EvaluationResult:
        exp = ctx.expected_answer
        act = ctx.actual_answer
        hallucinations: list[HallucinationDraft] = []

        if exp is None:
            score = 0.8 if (act and act.strip()) else 0.0
            explanation = (
                "No expected_answer provided; verified non-empty response."
                if score > 0
                else "Actual answer is empty."
            )
            status, match_cls = score_to_status_and_match(
                score,
                pass_threshold=ctx.pass_threshold,
                partial_threshold=ctx.partial_threshold,
            )
            return EvaluationResult(
                metric_name="answer_accuracy",
                score=score,
                status=status,
                explanation=explanation,
                metadata={"rule": "unsupervised_answer_presence"},
                expected_value=exp,
                actual_value=act,
                confidence_score=0.5,
                match_classification=match_cls,
            )

        if not act or not act.strip():
            hallucinations.append(
                HallucinationDraft(
                    category=HallucinationCategory.MISSING_INFORMATION,
                    severity=HallucinationSeverity.HIGH,
                    explanation="Agent produced an empty answer.",
                )
            )
            return EvaluationResult(
                metric_name="answer_accuracy",
                score=0.0,
                status=EvaluationStatus.FAIL,
                explanation="Expected a complete answer, but actual_answer was empty.",
                metadata={"rule": "token_f1_and_fact_check"},
                expected_value=exp,
                actual_value=act,
                confidence_score=1.0,
                match_classification=MatchClassification.MISMATCH,
                hallucinations=hallucinations,
            )

        exp_toks = _content_tokens(exp)
        act_toks = _content_tokens(act)
        overlap = len(exp_toks & act_toks)
        precision = overlap / len(act_toks) if act_toks else 0.0
        recall = overlap / len(exp_toks) if exp_toks else 0.0
        f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0

        # Check numeric / factual contradictions against expected_answer + retrieved_contexts + tool outputs
        allowed_numbers = _extract_numbers(exp)
        for c in ctx.retrieved_contexts:
            allowed_numbers |= _extract_numbers(c)
        for tc in ctx.tool_calls:
            if tc.response_payload is not None:
                allowed_numbers |= _extract_numbers(str(tc.response_payload))

        actual_numbers = _extract_numbers(act)
        ungrounded_numbers = actual_numbers - allowed_numbers

        score = round(max(0.0, f1 - (0.25 if ungrounded_numbers else 0.0)), 4)

        if ungrounded_numbers:
            hallucinations.append(
                HallucinationDraft(
                    category=HallucinationCategory.FACTUAL_ERROR,
                    severity=HallucinationSeverity.HIGH,
                    explanation=(
                        f"Answer introduced ungrounded numeric values not present in expected answer or tool context: {sorted(ungrounded_numbers)}."
                    ),
                )
            )
        elif score < ctx.partial_threshold:
            hallucinations.append(
                HallucinationDraft(
                    category=HallucinationCategory.UNSUPPORTED_CLAIM,
                    severity=HallucinationSeverity.MEDIUM,
                    explanation="Actual answer diverges significantly from expected ground truth.",
                )
            )

        status, match_cls = score_to_status_and_match(
            score,
            pass_threshold=ctx.pass_threshold,
            partial_threshold=ctx.partial_threshold,
        )
        return EvaluationResult(
            metric_name="answer_accuracy",
            score=score,
            status=status,
            explanation=(
                f"Token F1 accuracy={f1:.2f}"
                + (
                    f"; ungrounded numbers detected: {sorted(ungrounded_numbers)}"
                    if ungrounded_numbers
                    else "."
                )
            ),
            metadata={
                "precision": round(precision, 4),
                "recall": round(recall, 4),
                "f1": round(f1, 4),
                "ungrounded_numbers": sorted(ungrounded_numbers),
            },
            expected_value=exp,
            actual_value=act,
            confidence_score=0.9,
            match_classification=match_cls,
            hallucinations=hallucinations,
        )

    def _eval_answer_relevance(self, ctx: EvaluationContext) -> EvaluationResult:
        act = ctx.actual_answer
        if not act or not act.strip():
            return EvaluationResult(
                metric_name="answer_relevance",
                score=0.0,
                status=EvaluationStatus.FAIL,
                explanation="Answer is empty and therefore not relevant to the task.",
                metadata={"rule": "task_answer_overlap"},
                expected_value=ctx.task,
                actual_value=act,
                confidence_score=1.0,
                match_classification=MatchClassification.MISMATCH,
            )

        task_toks = _content_tokens(ctx.task) | _content_tokens(ctx.expected_intent)
        act_toks = _content_tokens(act)
        if not task_toks:
            score = 0.8
        else:
            coverage = len(task_toks & act_toks) / len(task_toks)
            score = round(min(1.0, 0.3 + 0.7 * coverage) if coverage > 0 else 0.1, 4)

        status, match_cls = score_to_status_and_match(
            score,
            pass_threshold=ctx.pass_threshold,
            partial_threshold=ctx.partial_threshold,
        )
        return EvaluationResult(
            metric_name="answer_relevance",
            score=score,
            status=status,
            explanation=f"Answer addresses task keywords with relevance score {score:.2f}.",
            metadata={"rule": "task_answer_overlap"},
            expected_value=ctx.task,
            actual_value=act,
            confidence_score=0.85,
            match_classification=match_cls,
        )

    def _eval_answer_completeness(self, ctx: EvaluationContext) -> EvaluationResult:
        exp = ctx.expected_answer
        act = ctx.actual_answer
        hallucinations: list[HallucinationDraft] = []

        if exp is None:
            score = 0.8 if (act and len(act.strip()) >= 10) else 0.3
            status, match_cls = score_to_status_and_match(
                score,
                pass_threshold=ctx.pass_threshold,
                partial_threshold=ctx.partial_threshold,
            )
            return EvaluationResult(
                metric_name="answer_completeness",
                score=score,
                status=status,
                explanation="No expected_answer provided; scored response substance.",
                metadata={"rule": "completeness_recall"},
                expected_value=exp,
                actual_value=act,
                confidence_score=0.5,
                match_classification=match_cls,
            )

        exp_toks = _content_tokens(exp)
        act_toks = _content_tokens(act)
        recall = (len(exp_toks & act_toks) / len(exp_toks)) if exp_toks else 1.0
        score = round(recall, 4)
        missing = sorted(exp_toks - act_toks)

        if score < ctx.partial_threshold and missing:
            hallucinations.append(
                HallucinationDraft(
                    category=HallucinationCategory.MISSING_INFORMATION,
                    severity=HallucinationSeverity.MEDIUM,
                    explanation=f"Answer omitted key expected terms: {missing[:10]}.",
                )
            )

        status, match_cls = score_to_status_and_match(
            score,
            pass_threshold=ctx.pass_threshold,
            partial_threshold=ctx.partial_threshold,
        )
        return EvaluationResult(
            metric_name="answer_completeness",
            score=score,
            status=status,
            explanation=f"Expected concept recall={score:.2f}"
            + (f"; missing terms={missing[:8]}" if missing else "."),
            metadata={"missing_terms": missing[:20]},
            expected_value=exp,
            actual_value=act,
            confidence_score=0.9,
            match_classification=match_cls,
            hallucinations=hallucinations,
        )

    @staticmethod
    def _values_equal(expected: Any, actual: Any) -> bool:
        if isinstance(expected, str) and isinstance(actual, str):
            return expected.strip().lower() == actual.strip().lower()
        return expected == actual
