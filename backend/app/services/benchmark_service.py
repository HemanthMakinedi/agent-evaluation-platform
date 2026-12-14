"""Benchmark execution runner and cross-evaluator comparison service."""

import hashlib
import json
import time
import uuid
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.base import utc_now
from app.evaluation.engine import EvaluationEngine
from app.models.agent import Agent
from app.models.agent_run import AgentRun
from app.models.benchmark import BenchmarkDataset, BenchmarkDatasetItem, EvaluationRun
from app.models.enums import EvaluationStatus, RunStatus, StepType, ToolCallStatus
from app.models.evaluation import Evaluation, HallucinationFinding
from app.models.evaluation_artifact import EvaluationArtifact
from app.models.evaluation_config import EvaluationConfig
from app.schemas.benchmark import (
    BenchmarkExecutionOverride,
    BenchmarkRunCreateRequest,
    EvaluatorComparisonGroup,
    EvaluatorComparisonMetric,
    RunEvaluatorComparisonResponse,
)
from app.services.agent_service import AgentNotFoundError
from app.services.analytics_service import AnalyticsService
from app.services.audit_service import AuditService
from app.services.dataset_service import DatasetNotFoundError, DatasetService
from app.services.run_trace_service import (
    RunNotFoundError,
    RunTraceService,
    StepInput,
    ToolCallInput,
)


class EmptyDatasetError(Exception):
    """Raised when attempting to execute a benchmark on an empty dataset."""


class BenchmarkRunNotFoundError(Exception):
    """Raised when a benchmark EvaluationRun cannot be located."""


class BenchmarkService:
    """Executes versioned benchmark datasets and compares evaluator outputs."""

    def __init__(
        self,
        *,
        dataset_service: Optional[DatasetService] = None,
        run_service: Optional[RunTraceService] = None,
        evaluation_engine: Optional[EvaluationEngine] = None,
        analytics_service: Optional[AnalyticsService] = None,
        audit_service: Optional[AuditService] = None,
    ) -> None:
        self._datasets = dataset_service or DatasetService()
        self._runs = run_service or RunTraceService()
        self._engine = evaluation_engine or EvaluationEngine()
        self._analytics = analytics_service or AnalyticsService()
        self._audit = audit_service or AuditService()

    async def _resolve_agent(
        self,
        session: AsyncSession,
        payload: BenchmarkRunCreateRequest,
    ) -> Agent:
        if payload.agent_id:
            agent = await session.scalar(
                select(Agent).where(Agent.agent_id == payload.agent_id)
            )
            if agent is None:
                raise AgentNotFoundError(f"Agent '{payload.agent_id}' not found.")
            return agent
        if payload.agent_name and payload.agent_version:
            agent = await session.scalar(
                select(Agent).where(
                    Agent.agent_name == payload.agent_name,
                    Agent.agent_version == payload.agent_version,
                )
            )
            if agent is None:
                raise AgentNotFoundError(
                    f"Agent '{payload.agent_name}' version '{payload.agent_version}' not found."
                )
            return agent
        raise AgentNotFoundError(
            "Provide either agent_id or both agent_name and agent_version."
        )

    @staticmethod
    def _build_config_snapshot(
        configs: list[EvaluationConfig],
    ) -> tuple[str, dict[str, Any], float]:
        active = sorted(configs, key=lambda c: c.evaluator_type)
        snapshot: dict[str, Any] = {}
        pass_thresholds: list[float] = []
        for cfg in active:
            snapshot[cfg.evaluator_type] = {
                "is_enabled": cfg.is_enabled,
                "pass_threshold": cfg.pass_threshold,
                "partial_threshold": cfg.partial_threshold,
                "timeout_seconds": cfg.timeout_seconds,
                "max_retries": cfg.max_retries,
                "metric_weights": cfg.metric_weights or {},
                "config_payload": cfg.config_payload or {},
                "updated_at": cfg.updated_at.isoformat() if cfg.updated_at else None,
            }
            pass_thresholds.append(float(cfg.pass_threshold))
        digest = hashlib.sha256(
            json.dumps(snapshot, sort_keys=True).encode("utf-8")
        ).hexdigest()[:8]
        config_version = f"cfg-{digest}"
        effective_pass = (
            min(pass_thresholds) if pass_thresholds else 0.75
        )
        return config_version, snapshot, effective_pass

    @staticmethod
    def _match_override(
        index: int,
        item: BenchmarkDatasetItem,
        overrides: list[BenchmarkExecutionOverride],
    ) -> Optional[BenchmarkExecutionOverride]:
        # An explicit item index is unambiguous and must win even when a
        # broader task-level override appears earlier in the request.
        for ov in overrides:
            if ov.item_index is not None and ov.item_index == index:
                return ov
        for ov in overrides:
            if ov.item_index is None and ov.task and ov.task.strip() == item.task.strip():
                return ov
        return None

    @staticmethod
    def _synthesize_execution(
        item: BenchmarkDatasetItem,
        override: Optional[BenchmarkExecutionOverride],
        simulation_profile: str,
    ) -> dict[str, Any]:
        contexts = (
            override.retrieved_contexts
            if override and override.retrieved_contexts is not None
            else list(item.reference_contexts or [])
        )
        if not contexts and item.expected_answer:
            contexts = [f"Reference result: {item.expected_answer}"]

        if override is not None:
            actual_intent = (
                override.actual_intent
                if override.actual_intent is not None
                else item.expected_intent
            )
            actual_tool = (
                override.actual_tool
                if override.actual_tool is not None
                else item.expected_tool
            )
            actual_args = (
                override.actual_arguments
                if override.actual_arguments is not None
                else item.expected_arguments
            )
            actual_answer = (
                override.actual_answer
                if override.actual_answer is not None
                else item.expected_answer
            )
            actual_outcome = (
                override.actual_outcome
                if override.actual_outcome is not None
                else (item.expected_outcome or "success")
            )
            run_status = override.status
            retry_count = override.retry_count
            retry_succeeded = override.retry_succeeded
            latency_ms = override.latency_ms
        elif simulation_profile == "degraded":
            actual_intent = item.expected_intent
            actual_tool = "fallback_search_tool" if item.expected_tool else None
            actual_args = {}
            actual_answer = (
                f"Estimated unverified figure 9999 unrelated to {item.task}."
            )
            actual_outcome = "partial"
            run_status = RunStatus.COMPLETED
            retry_count = 1
            retry_succeeded = False
            latency_ms = 140.0
        else:
            actual_intent = item.expected_intent
            actual_tool = item.expected_tool
            actual_args = item.expected_arguments
            actual_answer = item.expected_answer
            actual_outcome = item.expected_outcome or "success"
            run_status = RunStatus.COMPLETED
            retry_count = 0
            retry_succeeded = None
            latency_ms = 75.0

        tool_calls: list[ToolCallInput] = []
        if actual_tool or item.expected_tool:
            tc_status = (
                ToolCallStatus.SUCCESS
                if run_status == RunStatus.COMPLETED
                else ToolCallStatus.ERROR
            )
            tool_calls.append(
                ToolCallInput(
                    tool_name=actual_tool or item.expected_tool or "unknown_tool",
                    expected_tool_name=item.expected_tool,
                    status=tc_status,
                    arguments=actual_args,
                    expected_arguments=item.expected_arguments,
                    response_payload=(
                        {"answer": actual_answer} if actual_answer else None
                    ),
                    latency_ms=round(latency_ms * 0.4, 2),
                    attempt_number=1 + retry_count,
                    is_retry=retry_count > 0,
                    step_sequence_order=3,
                )
            )

        steps = [
            StepInput(
                step_type=StepType.USER_TASK,
                sequence_order=1,
                input_payload={"task": item.task},
                latency_ms=5.0,
            ),
            StepInput(
                step_type=StepType.TOOL_SELECTION,
                sequence_order=2,
                output_payload={"selected_tool": actual_tool},
                latency_ms=15.0,
            ),
            StepInput(
                step_type=StepType.TOOL_CALL,
                sequence_order=3,
                input_payload=actual_args,
                output_payload={"contexts": contexts},
                latency_ms=round(latency_ms * 0.4, 2),
            ),
            StepInput(
                step_type=StepType.FINAL_ANSWER,
                sequence_order=4,
                output_payload={"answer": actual_answer},
                latency_ms=20.0,
            ),
        ]

        return {
            "actual_intent": actual_intent,
            "actual_tool": actual_tool,
            "actual_arguments": actual_args,
            "actual_answer": actual_answer,
            "actual_outcome": actual_outcome,
            "retrieved_contexts": contexts,
            "status": run_status,
            "retry_count": retry_count,
            "retry_succeeded": retry_succeeded,
            "latency_ms": latency_ms,
            "steps": steps,
            "tool_calls": tool_calls,
        }

    async def run_benchmark(
        self,
        session: AsyncSession,
        payload: BenchmarkRunCreateRequest,
    ) -> EvaluationRun:
        """Execute a benchmark dataset against a specific agent version and persist run metrics."""
        dataset = await self._datasets.get_dataset(session, payload.dataset_id)
        if not dataset.items:
            raise EmptyDatasetError(
                f"Dataset '{dataset.dataset_name}' ({dataset.dataset_version}) has no items."
            )

        agent = await self._resolve_agent(session, payload)
        cfg_stmt = select(EvaluationConfig).where(EvaluationConfig.is_enabled.is_(True))
        if payload.evaluator_types:
            cfg_stmt = cfg_stmt.where(
                EvaluationConfig.evaluator_type.in_(payload.evaluator_types)
            )
        enabled_configs = list((await session.scalars(cfg_stmt)).all())
        config_version, config_snapshot, effective_pass = self._build_config_snapshot(
            enabled_configs
        )
        weights_map = {
            cfg.evaluator_type: dict(cfg.metric_weights or {})
            for cfg in enabled_configs
        }

        started_wall = time.perf_counter()
        eval_run = EvaluationRun(
            evaluation_run_id=str(uuid.uuid4()),
            dataset_id=dataset.id,
            agent_id=agent.id,
            agent_version=agent.agent_version,
            dataset_version=dataset.dataset_version,
            evaluation_config_version=config_version,
            evaluation_config_snapshot=config_snapshot,
            total_items=len(dataset.items),
            completed_items=0,
            passed_items=0,
            failed_items=0,
            skipped_items=0,
            status=RunStatus.RUNNING.value,
            started_at=utc_now(),
        )
        session.add(eval_run)
        await session.flush()

        item_scores: list[float] = []
        hallucinated_items = 0
        tool_matches = 0
        tool_checks = 0

        for idx, item in enumerate(dataset.items):
            override = self._match_override(idx, item, payload.item_overrides)
            if override is not None and override.skip:
                eval_run.skipped_items += 1
                continue

            synth = self._synthesize_execution(item, override, payload.simulation_profile)
            run = await self._runs.create_run(
                session,
                agent_id=agent.agent_id,
                task=item.task,
                expected_intent=item.expected_intent,
                actual_intent=synth["actual_intent"],
                expected_tool=item.expected_tool,
                actual_tool=synth["actual_tool"],
                expected_arguments=item.expected_arguments,
                actual_arguments=synth["actual_arguments"],
                expected_answer=item.expected_answer,
                actual_answer=synth["actual_answer"],
                expected_outcome=item.expected_outcome or "success",
                actual_outcome=synth["actual_outcome"],
                retrieved_contexts=synth["retrieved_contexts"],
                status=synth["status"],
                retry_count=synth["retry_count"],
                retry_succeeded=synth["retry_succeeded"],
                total_latency_ms=synth["latency_ms"],
                steps=synth["steps"],
                tool_calls=synth["tool_calls"],
                dataset_item_db_id=item.id,
                actor=payload.actor,
            )

            evals = await self._engine.evaluate_run(
                session,
                run,
                evaluator_types=payload.evaluator_types,
                evaluation_run_id=eval_run.id,
            )

            weighted_score, _ = self._analytics.compute_weighted_average(
                evals, weights_map
            )
            if weighted_score is not None:
                item_scores.append(weighted_score)

            item_hallucinations = int(
                (
                    await session.scalar(
                        select(HallucinationFinding.id).where(
                            HallucinationFinding.run_id == run.id
                        )
                    )
                )
                is not None
            )
            hallucinated_items += item_hallucinations

            if item.expected_tool:
                tool_checks += 1
                if (synth["actual_tool"] or "").strip().lower() == item.expected_tool.strip().lower():
                    tool_matches += 1

            eval_run.completed_items += 1
            item_passed = (
                weighted_score is not None
                and weighted_score >= effective_pass
                and run.status == RunStatus.COMPLETED.value
            )
            if item_passed:
                eval_run.passed_items += 1
            else:
                eval_run.failed_items += 1

        executed = eval_run.completed_items
        eval_run.average_score = (
            round(sum(item_scores) / len(item_scores), 4) if item_scores else None
        )
        eval_run.pass_rate = (
            round((eval_run.passed_items / executed) * 100.0, 2) if executed else 0.0
        )
        eval_run.hallucination_rate = (
            round((hallucinated_items / executed) * 100.0, 2) if executed else 0.0
        )
        eval_run.tool_accuracy = (
            round((tool_matches / tool_checks) * 100.0, 2) if tool_checks else 100.0
        )
        eval_run.duration_ms = round((time.perf_counter() - started_wall) * 1000.0, 3)
        eval_run.status = RunStatus.COMPLETED.value
        eval_run.completed_at = utc_now()

        await self._audit.record_change(
            session,
            entity_type="evaluation_run",
            entity_id=eval_run.evaluation_run_id,
            change_type="benchmark_completed",
            actor=payload.actor,
            new_value={
                "dataset_id": dataset.dataset_id,
                "dataset_version": dataset.dataset_version,
                "agent_id": agent.agent_id,
                "agent_version": agent.agent_version,
                "evaluation_config_version": eval_run.evaluation_config_version,
                "passed_items": eval_run.passed_items,
                "failed_items": eval_run.failed_items,
                "skipped_items": eval_run.skipped_items,
                "average_score": eval_run.average_score,
            },
            commit=False,
        )
        await session.commit()
        return await self.get_benchmark_run(session, eval_run.evaluation_run_id)

    async def list_benchmark_runs(
        self,
        session: AsyncSession,
        *,
        dataset_id: Optional[str] = None,
        agent_id: Optional[str] = None,
        agent_version: Optional[str] = None,
    ) -> list[EvaluationRun]:
        """List historical benchmark execution runs with optional filters."""
        stmt = (
            select(EvaluationRun)
            .options(
                selectinload(EvaluationRun.dataset),
                selectinload(EvaluationRun.agent),
            )
            .execution_options(populate_existing=True)
        )
        if dataset_id:
            stmt = stmt.join(BenchmarkDataset, EvaluationRun.dataset_id == BenchmarkDataset.id).where(
                BenchmarkDataset.dataset_id == dataset_id
            )
        if agent_id:
            stmt = stmt.join(Agent, EvaluationRun.agent_id == Agent.id).where(
                Agent.agent_id == agent_id
            )
        if agent_version:
            stmt = stmt.where(EvaluationRun.agent_version == agent_version)

        stmt = stmt.order_by(EvaluationRun.started_at.desc(), EvaluationRun.id.desc())
        return list((await session.scalars(stmt)).all())

    async def get_benchmark_run(
        self,
        session: AsyncSession,
        evaluation_run_id: str,
    ) -> EvaluationRun:
        """Retrieve a benchmark execution run by public evaluation_run_id."""
        stmt = (
            select(EvaluationRun)
            .options(
                selectinload(EvaluationRun.dataset),
                selectinload(EvaluationRun.agent),
            )
            .where(EvaluationRun.evaluation_run_id == evaluation_run_id)
            .execution_options(populate_existing=True)
        )
        row = await session.scalar(stmt)
        if row is None:
            raise BenchmarkRunNotFoundError(
                f"Benchmark run '{evaluation_run_id}' not found."
            )
        return row

    async def compare_run_evaluators(
        self,
        session: AsyncSession,
        run_id: str,
    ) -> RunEvaluatorComparisonResponse:
        """Compare RuleBased, DeepEval, and RAGAS results persisted for a single AgentRun."""
        run = await session.scalar(
            select(AgentRun)
            .options(selectinload(AgentRun.agent))
            .where(AgentRun.run_id == run_id)
        )
        if run is None:
            raise RunNotFoundError(f"AgentRun '{run_id}' not found.")

        evals = list(
            (
                await session.scalars(
                    select(Evaluation)
                    .options(selectinload(Evaluation.hallucination_findings))
                    .where(Evaluation.run_id == run.id)
                    .order_by(Evaluation.evaluator_type.asc(), Evaluation.id.asc())
                )
            ).all()
        )
        artifacts = list(
            (
                await session.scalars(
                    select(EvaluationArtifact).where(
                        EvaluationArtifact.run_id == run.id
                    )
                )
            ).all()
        )
        artifact_counts: dict[str, int] = {}
        for art in artifacts:
            artifact_counts[art.evaluator_type] = (
                artifact_counts.get(art.evaluator_type, 0) + 1
            )

        grouped: dict[str, list[Evaluation]] = {}
        for ev in evals:
            grouped.setdefault(ev.evaluator_type, []).append(ev)

        groups: list[EvaluatorComparisonGroup] = []
        avg_values: list[float] = []
        for evaluator_type in sorted(grouped.keys()):
            items = grouped[evaluator_type]
            scores = [float(ev.score) for ev in items if ev.score is not None]
            avg = round(sum(scores) / len(scores), 4) if scores else None
            if avg is not None:
                avg_values.append(avg)

            hall_count = sum(len(ev.hallucination_findings) for ev in items)
            groups.append(
                EvaluatorComparisonGroup(
                    evaluator_type=evaluator_type,
                    average_score=avg,
                    passed_count=sum(
                        1 for ev in items if ev.status == EvaluationStatus.PASS.value
                    ),
                    failed_count=sum(
                        1 for ev in items if ev.status == EvaluationStatus.FAIL.value
                    ),
                    partial_count=sum(
                        1 for ev in items if ev.status == EvaluationStatus.PARTIAL.value
                    ),
                    error_count=sum(
                        1 for ev in items if ev.status == EvaluationStatus.ERROR.value
                    ),
                    hallucination_count=hall_count,
                    artifact_count=artifact_counts.get(evaluator_type, 0),
                    metrics=[
                        EvaluatorComparisonMetric(
                            evaluation_id=ev.evaluation_id,
                            metric_name=ev.metric_name,
                            score=ev.score,
                            status=ev.status,
                            match_classification=ev.match_classification,
                            explanation=ev.explanation,
                            execution_time_ms=ev.execution_time_ms,
                        )
                        for ev in items
                    ],
                )
            )

        spread = (
            round(max(avg_values) - min(avg_values), 4)
            if len(avg_values) >= 2
            else 0.0 if len(avg_values) == 1 else None
        )

        return RunEvaluatorComparisonResponse(
            run_id=run.run_id,
            task=run.task,
            agent_name=run.agent.agent_name if run.agent else None,
            agent_version=run.agent.agent_version if run.agent else None,
            evaluators=groups,
            score_spread=spread,
        )
