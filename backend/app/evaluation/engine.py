"""Evaluation Engine orchestrating evaluators, retries, timeouts, findings, and artifacts."""

import asyncio
import logging
import time
import uuid
from typing import Awaitable, Callable, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import sanitize_mapping, scrub_secrets
from app.evaluation.base import (
    BaseEvaluator,
    EvaluationContext,
    EvaluationResult,
    StepSnapshot,
    ToolCallSnapshot,
)
from app.evaluation.registry import EvaluatorRegistry
from app.models.agent_run import AgentRun
from app.models.enums import EvaluationStatus
from app.models.evaluation import Evaluation, HallucinationFinding
from app.models.evaluation_artifact import EvaluationArtifact
from app.models.evaluation_config import EvaluationConfig

logger = logging.getLogger("app.evaluation")

SleepCallable = Callable[[float], Awaitable[None]]


class EvaluationEngine:
    """Runs configured evaluators on AgentRuns and persists evaluations, findings, and artifacts."""

    def __init__(
        self,
        *,
        registry: Optional[EvaluatorRegistry] = None,
        sleep_fn: SleepCallable = asyncio.sleep,
        backoff_base_seconds: float = 0.25,
    ) -> None:
        self._registry = registry or EvaluatorRegistry()
        self._sleep = sleep_fn
        self._backoff_base = backoff_base_seconds

    async def evaluate_run(
        self,
        session: AsyncSession,
        run: AgentRun,
        *,
        evaluator_types: Optional[list[str]] = None,
        evaluation_run_id: Optional[int] = None,
    ) -> list[Evaluation]:
        """Execute enabled evaluators on an AgentRun and persist results, findings, and artifacts."""
        stmt = select(EvaluationConfig).where(EvaluationConfig.is_enabled.is_(True))
        if evaluator_types:
            stmt = stmt.where(EvaluationConfig.evaluator_type.in_(evaluator_types))
        configs = list((await session.scalars(stmt)).all())

        persisted_evals: list[Evaluation] = []
        for cfg in configs:
            evaluator = self._registry.get(cfg.evaluator_type)
            if evaluator is None:
                continue

            ctx = self._build_context(run, cfg)
            evals = await self._run_single_evaluator(
                session=session,
                run=run,
                evaluator=evaluator,
                config=cfg,
                context=ctx,
                evaluation_run_id=evaluation_run_id,
            )
            persisted_evals.extend(evals)

        await session.commit()
        return persisted_evals

    def _build_context(self, run: AgentRun, cfg: EvaluationConfig) -> EvaluationContext:
        return EvaluationContext(
            run_id=run.run_id,
            task=run.task,
            expected_intent=run.expected_intent,
            actual_intent=run.actual_intent,
            expected_tool=run.expected_tool,
            actual_tool=run.actual_tool,
            expected_arguments=run.expected_arguments,
            actual_arguments=run.actual_arguments,
            expected_answer=run.expected_answer,
            actual_answer=run.actual_answer,
            expected_outcome=run.expected_outcome,
            actual_outcome=run.actual_outcome,
            retrieved_contexts=list(run.retrieved_contexts or []),
            status=run.status,
            retry_count=run.retry_count,
            retry_succeeded=run.retry_succeeded,
            total_latency_ms=run.total_latency_ms,
            steps=[
                StepSnapshot(
                    sequence_order=s.sequence_order,
                    step_type=s.step_type,
                    input_payload=s.input_payload,
                    output_payload=s.output_payload,
                    latency_ms=s.latency_ms,
                    status=s.status,
                )
                for s in run.steps
            ],
            tool_calls=[
                ToolCallSnapshot(
                    tool_name=t.tool_name,
                    expected_tool_name=t.expected_tool_name,
                    arguments=t.arguments,
                    expected_arguments=t.expected_arguments,
                    response_payload=t.response_payload,
                    latency_ms=t.latency_ms,
                    status=t.status,
                    error_message=t.error_message,
                    attempt_number=t.attempt_number,
                    is_retry=t.is_retry,
                )
                for t in run.tool_calls
            ],
            pass_threshold=cfg.pass_threshold,
            partial_threshold=cfg.partial_threshold,
            config_payload=dict(cfg.config_payload or {}),
        )

    async def _run_single_evaluator(
        self,
        *,
        session: AsyncSession,
        run: AgentRun,
        evaluator: BaseEvaluator,
        config: EvaluationConfig,
        context: EvaluationContext,
        evaluation_run_id: Optional[int],
    ) -> list[Evaluation]:
        start = time.perf_counter()
        attempts = 0
        last_error: Optional[Exception] = None
        results: list[EvaluationResult] = []

        for attempt in range(1, config.max_retries + 2):
            attempts = attempt
            try:
                results = await asyncio.wait_for(
                    evaluator.evaluate(context),
                    timeout=config.timeout_seconds,
                )
                last_error = None
                break
            except Exception as exc:
                last_error = exc
                if attempt <= config.max_retries:
                    await self._sleep(self._backoff_base * (2 ** (attempt - 1)))
                    continue

        elapsed_ms = round((time.perf_counter() - start) * 1000.0, 3)

        if last_error is not None:
            is_timeout = isinstance(last_error, asyncio.TimeoutError)
            safe_error = scrub_secrets(str(last_error))
            err_eval = Evaluation(
                evaluation_id=str(uuid.uuid4()),
                run_id=run.id,
                evaluation_run_id=evaluation_run_id,
                evaluator_type=evaluator.evaluator_type,
                metric_name=f"{evaluator.evaluator_type}_execution",
                score=None,
                confidence_score=0.0,
                status=EvaluationStatus.ERROR.value,
                match_classification=None,
                expected_value="evaluation_success",
                actual_value="timeout" if is_timeout else "error",
                explanation=(
                    f"Evaluator '{evaluator.evaluator_type}' timed out after {config.timeout_seconds}s."
                    if is_timeout
                    else f"Evaluator '{evaluator.evaluator_type}' failed: {safe_error}"
                ),
                extra_metadata={"attempts": attempts, "timeout": is_timeout},
                execution_time_ms=elapsed_ms,
            )
            session.add(err_eval)
            await session.flush()

            session.add(
                EvaluationArtifact(
                    artifact_id=str(uuid.uuid4()),
                    run_id=run.id,
                    evaluation_id=err_eval.id,
                    evaluator_type=evaluator.evaluator_type,
                    artifact_type="error_debug",
                    raw_output=sanitize_mapping({"error": safe_error, "timeout": is_timeout}),
                    evaluator_metadata=sanitize_mapping(
                        {"attempts": attempts, "execution_time_ms": elapsed_ms}
                    ),
                    debug_info=sanitize_mapping({"config_timeout_seconds": config.timeout_seconds}),
                )
            )
            logger.error(
                "Evaluator execution failed",
                extra={
                    "run_id": run.run_id,
                    "evaluator_type": evaluator.evaluator_type,
                    "attempts": attempts,
                    "timeout": is_timeout,
                },
            )
            return [err_eval]

        per_metric_ms = round(elapsed_ms / len(results), 3) if results else elapsed_ms
        created_evals: list[Evaluation] = []
        raw_results_payload: list[dict] = []

        for res in results:
            eval_row = Evaluation(
                evaluation_id=str(uuid.uuid4()),
                run_id=run.id,
                evaluation_run_id=evaluation_run_id,
                evaluator_type=evaluator.evaluator_type,
                metric_name=res.metric_name,
                score=res.score,
                confidence_score=max(0.0, min(1.0, float(res.confidence_score))),
                status=res.status.value,
                match_classification=(
                    res.match_classification.value if res.match_classification else None
                ),
                expected_value=sanitize_mapping({"v": res.expected_value})["v"],
                actual_value=sanitize_mapping({"v": res.actual_value})["v"],
                explanation=scrub_secrets(res.explanation),
                extra_metadata=sanitize_mapping(res.metadata) if res.metadata else None,
                execution_time_ms=per_metric_ms,
            )
            session.add(eval_row)
            await session.flush()
            created_evals.append(eval_row)

            for finding in res.hallucinations:
                session.add(
                    HallucinationFinding(
                        finding_id=str(uuid.uuid4()),
                        run_id=run.id,
                        evaluation_id=eval_row.id,
                        category=finding.category.value,
                        severity=finding.severity.value,
                        explanation=finding.explanation,
                    )
                )

            raw_results_payload.append(
                {
                    "evaluation_id": eval_row.evaluation_id,
                    "metric_name": res.metric_name,
                    "score": res.score,
                    "confidence_score": eval_row.confidence_score,
                    "status": res.status.value,
                    "match_classification": eval_row.match_classification,
                    "metadata": eval_row.extra_metadata or {},
                }
            )

        session.add(
            EvaluationArtifact(
                artifact_id=str(uuid.uuid4()),
                run_id=run.id,
                evaluation_id=created_evals[0].id if created_evals else None,
                evaluator_type=evaluator.evaluator_type,
                artifact_type="raw_output",
                raw_output=sanitize_mapping({"metrics": raw_results_payload}),
                evaluator_metadata=sanitize_mapping(
                    {
                        "attempts": attempts,
                        "execution_time_ms": elapsed_ms,
                        "pass_threshold": config.pass_threshold,
                        "partial_threshold": config.partial_threshold,
                        "mode": (config.config_payload or {}).get("mode", "default"),
                    }
                ),
                debug_info=sanitize_mapping(
                    {"run_status": run.status, "step_count": len(run.steps)}
                ),
            )
        )

        logger.info(
            "Evaluator completed",
            extra={
                "run_id": run.run_id,
                "evaluator_type": evaluator.evaluator_type,
                "metric_count": len(created_evals),
                "execution_time_ms": elapsed_ms,
            },
        )
        return created_evals
