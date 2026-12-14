"""Agent Run tracking, replayable trace storage, and tool call recording service."""

import logging
import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.security import sanitize_mapping, scrub_secrets
from app.db.base import utc_now
from app.models.agent import Agent
from app.models.agent_run import AgentRun
from app.models.agent_step import AgentStep
from app.models.enums import TERMINAL_RUN_STATUSES, RunStatus, StepType, ToolCallStatus
from app.models.evaluation import Evaluation
from app.models.tool_call import ToolCall
from app.services.agent_service import AgentNotFoundError
from app.services.audit_service import AuditService

logger = logging.getLogger("app.runs")


class RunNotFoundError(Exception):
    """Raised when an AgentRun cannot be located."""


class TraceImmutableError(Exception):
    """Raised when attempting to modify or append to a finalized trace."""


class InvalidRunStateError(Exception):
    """Raised when a run lifecycle transition or payload is invalid."""


@dataclass(frozen=True)
class StepInput:
    """Normalized input for creating an AgentStep."""

    step_type: StepType
    sequence_order: Optional[int] = None
    input_payload: Optional[dict[str, Any]] = None
    output_payload: Optional[dict[str, Any]] = None
    latency_ms: float = 0.0
    status: str = "success"
    timestamp: Optional[datetime] = None


@dataclass(frozen=True)
class ToolCallInput:
    """Normalized input for recording a ToolCall."""

    tool_name: str
    status: ToolCallStatus
    expected_tool_name: Optional[str] = None
    arguments: Optional[dict[str, Any]] = None
    expected_arguments: Optional[dict[str, Any]] = None
    response_payload: Optional[dict[str, Any]] = None
    latency_ms: float = 0.0
    error_message: Optional[str] = None
    attempt_number: int = 1
    is_retry: bool = False
    step_sequence_order: Optional[int] = None
    step_id: Optional[str] = None


class RunTraceService:
    """Manages agent execution runs, replayable trace steps, and tool calls."""

    def __init__(self, audit_service: Optional[AuditService] = None) -> None:
        self._audit = audit_service or AuditService()

    async def _resolve_agent(
        self,
        session: AsyncSession,
        *,
        agent_id: Optional[str],
        agent_name: Optional[str],
        agent_version: Optional[str],
    ) -> Agent:
        if agent_id:
            agent = await session.scalar(select(Agent).where(Agent.agent_id == agent_id))
            if agent is None:
                raise AgentNotFoundError(f"Agent '{agent_id}' not found.")
            return agent

        if agent_name and agent_version:
            agent = await session.scalar(
                select(Agent).where(
                    Agent.agent_name == agent_name,
                    Agent.agent_version == agent_version,
                )
            )
            if agent is None:
                raise AgentNotFoundError(
                    f"Agent '{agent_name}' version '{agent_version}' not found."
                )
            return agent

        raise InvalidRunStateError(
            "Either 'agent_id' or both 'agent_name' and 'agent_version' must be provided."
        )

    async def create_run(
        self,
        session: AsyncSession,
        *,
        agent_id: Optional[str] = None,
        agent_name: Optional[str] = None,
        agent_version: Optional[str] = None,
        task: str,
        expected_intent: Optional[str] = None,
        actual_intent: Optional[str] = None,
        expected_tool: Optional[str] = None,
        actual_tool: Optional[str] = None,
        expected_arguments: Optional[dict[str, Any]] = None,
        actual_arguments: Optional[dict[str, Any]] = None,
        expected_answer: Optional[str] = None,
        actual_answer: Optional[str] = None,
        expected_outcome: Optional[str] = None,
        actual_outcome: Optional[str] = None,
        retrieved_contexts: Optional[list[str]] = None,
        status: RunStatus = RunStatus.COMPLETED,
        retry_count: Optional[int] = None,
        retry_succeeded: Optional[bool] = None,
        total_latency_ms: Optional[float] = None,
        started_at: Optional[datetime] = None,
        completed_at: Optional[datetime] = None,
        steps: Optional[list[StepInput]] = None,
        tool_calls: Optional[list[ToolCallInput]] = None,
        dataset_item_db_id: Optional[int] = None,
        actor: str = "system",
    ) -> AgentRun:
        """Create an AgentRun with optional initial trace steps and tool calls."""
        agent = await self._resolve_agent(
            session,
            agent_id=agent_id,
            agent_name=agent_name,
            agent_version=agent_version,
        )

        step_inputs = steps or []
        tool_inputs = tool_calls or []

        computed_retries = retry_count
        if computed_retries is None:
            retry_tc = sum(1 for tc in tool_inputs if tc.is_retry)
            retry_st = sum(1 for s in step_inputs if s.step_type == StepType.RETRY)
            computed_retries = max(retry_tc, retry_st)

        computed_latency = total_latency_ms
        if computed_latency is None:
            step_lat = sum(float(s.latency_ms) for s in step_inputs)
            tc_lat = sum(float(tc.latency_ms) for tc in tool_inputs)
            computed_latency = round(step_lat if step_lat > 0 else tc_lat, 3)

        now = utc_now()
        is_terminal = status.value in TERMINAL_RUN_STATUSES

        run = AgentRun(
            run_id=str(uuid.uuid4()),
            agent_id=agent.id,
            dataset_item_id=dataset_item_db_id,
            task=scrub_secrets(task),
            expected_intent=scrub_secrets(expected_intent) if expected_intent is not None else None,
            actual_intent=scrub_secrets(actual_intent) if actual_intent is not None else None,
            expected_tool=scrub_secrets(expected_tool) if expected_tool is not None else None,
            actual_tool=scrub_secrets(actual_tool) if actual_tool is not None else None,
            expected_arguments=(
                sanitize_mapping(expected_arguments) if expected_arguments is not None else None
            ),
            actual_arguments=(
                sanitize_mapping(actual_arguments) if actual_arguments is not None else None
            ),
            expected_answer=scrub_secrets(expected_answer) if expected_answer is not None else None,
            actual_answer=scrub_secrets(actual_answer) if actual_answer is not None else None,
            expected_outcome=scrub_secrets(expected_outcome) if expected_outcome is not None else None,
            actual_outcome=scrub_secrets(actual_outcome) if actual_outcome is not None else None,
            retrieved_contexts=(
                [scrub_secrets(ctx) for ctx in retrieved_contexts]
                if retrieved_contexts is not None
                else None
            ),
            status=status.value,
            retry_count=computed_retries,
            retry_succeeded=retry_succeeded,
            total_latency_ms=float(computed_latency),
            started_at=started_at or now,
            completed_at=completed_at or (now if is_terminal else None),
        )
        session.add(run)
        await session.flush()

        seq_to_step: dict[int, AgentStep] = {}
        next_seq = 1
        for step_in in step_inputs:
            seq = step_in.sequence_order if step_in.sequence_order is not None else next_seq
            next_seq = max(next_seq, seq + 1)
            step_row = AgentStep(
                step_id=str(uuid.uuid4()),
                run_id=run.id,
                sequence_order=seq,
                step_type=step_in.step_type.value,
                input_payload=sanitize_mapping(step_in.input_payload)
                if step_in.input_payload is not None
                else None,
                output_payload=sanitize_mapping(step_in.output_payload)
                if step_in.output_payload is not None
                else None,
                latency_ms=step_in.latency_ms,
                status=step_in.status,
                timestamp=step_in.timestamp or now,
            )
            session.add(step_row)
            await session.flush()
            seq_to_step[seq] = step_row

        for tc_in in tool_inputs:
            linked_step_id: Optional[int] = None
            if tc_in.step_sequence_order is not None and tc_in.step_sequence_order in seq_to_step:
                linked_step_id = seq_to_step[tc_in.step_sequence_order].id
            tc_row = ToolCall(
                tool_call_id=str(uuid.uuid4()),
                run_id=run.id,
                step_id=linked_step_id,
                tool_name=tc_in.tool_name,
                expected_tool_name=tc_in.expected_tool_name or expected_tool,
                arguments=sanitize_mapping(tc_in.arguments)
                if tc_in.arguments is not None
                else None,
                expected_arguments=sanitize_mapping(
                    tc_in.expected_arguments or expected_arguments
                )
                if (tc_in.expected_arguments or expected_arguments) is not None
                else None,
                response_payload=sanitize_mapping(tc_in.response_payload)
                if tc_in.response_payload is not None
                else None,
                latency_ms=tc_in.latency_ms,
                status=tc_in.status.value,
                error_message=scrub_secrets(tc_in.error_message)
                if tc_in.error_message is not None
                else None,
                attempt_number=tc_in.attempt_number,
                is_retry=tc_in.is_retry,
            )
            session.add(tc_row)

        await self._audit.record_change(
            session,
            entity_type="agent_run",
            entity_id=run.run_id,
            change_type="create",
            actor=actor,
            previous_value=None,
            new_value={
                "run_id": run.run_id,
                "agent_id": agent.agent_id,
                "status": run.status,
                "steps": len(step_inputs),
                "tool_calls": len(tool_inputs),
            },
            commit=False,
        )

        await session.commit()

        logger.info(
            "Agent run recorded",
            extra={
                "run_id": run.run_id,
                "agent_name": agent.agent_name,
                "agent_version": agent.agent_version,
                "status": run.status,
                "steps": len(step_inputs),
                "tool_calls": len(tool_inputs),
            },
        )
        return await self.get_run_detail(session, run.run_id)

    async def append_step(
        self,
        session: AsyncSession,
        *,
        run_id: str,
        step: StepInput,
    ) -> AgentStep:
        """Append a trace step to a non-terminal AgentRun."""
        run = await session.scalar(select(AgentRun).where(AgentRun.run_id == run_id))
        if run is None:
            raise RunNotFoundError(f"AgentRun '{run_id}' not found.")
        if run.status in TERMINAL_RUN_STATUSES:
            raise TraceImmutableError(
                f"Cannot append step: trace for run '{run_id}' is finalized ({run.status}) and immutable."
            )

        if step.sequence_order is not None:
            seq = step.sequence_order
        else:
            max_seq = await session.scalar(
                select(func.coalesce(func.max(AgentStep.sequence_order), 0)).where(
                    AgentStep.run_id == run.id
                )
            )
            seq = int(max_seq or 0) + 1

        if run.status == RunStatus.CREATED.value:
            run.status = RunStatus.RUNNING.value

        if step.step_type == StepType.RETRY:
            run.retry_count += 1

        step_row = AgentStep(
            step_id=str(uuid.uuid4()),
            run_id=run.id,
            sequence_order=seq,
            step_type=step.step_type.value,
            input_payload=sanitize_mapping(step.input_payload)
            if step.input_payload is not None
            else None,
            output_payload=sanitize_mapping(step.output_payload)
            if step.output_payload is not None
            else None,
            latency_ms=step.latency_ms,
            status=step.status,
            timestamp=step.timestamp or utc_now(),
        )
        session.add(step_row)
        await session.commit()
        await session.refresh(step_row)
        return step_row

    async def append_tool_call(
        self,
        session: AsyncSession,
        *,
        run_id: str,
        tool_call: ToolCallInput,
    ) -> ToolCall:
        """Record a tool call on a non-terminal AgentRun."""
        run = await session.scalar(select(AgentRun).where(AgentRun.run_id == run_id))
        if run is None:
            raise RunNotFoundError(f"AgentRun '{run_id}' not found.")
        if run.status in TERMINAL_RUN_STATUSES:
            raise TraceImmutableError(
                f"Cannot record tool call: trace for run '{run_id}' is finalized ({run.status}) and immutable."
            )

        linked_step_id: Optional[int] = None
        if tool_call.step_id:
            step_row = await session.scalar(
                select(AgentStep).where(
                    AgentStep.step_id == tool_call.step_id,
                    AgentStep.run_id == run.id,
                )
            )
            if step_row is not None:
                linked_step_id = step_row.id

        if run.status == RunStatus.CREATED.value:
            run.status = RunStatus.RUNNING.value

        if tool_call.is_retry:
            run.retry_count += 1

        tc_row = ToolCall(
            tool_call_id=str(uuid.uuid4()),
            run_id=run.id,
            step_id=linked_step_id,
            tool_name=tool_call.tool_name,
            expected_tool_name=tool_call.expected_tool_name or run.expected_tool,
            arguments=sanitize_mapping(tool_call.arguments)
            if tool_call.arguments is not None
            else None,
            expected_arguments=sanitize_mapping(tool_call.expected_arguments) if tool_call.expected_arguments is not None else run.expected_arguments,
            response_payload=sanitize_mapping(tool_call.response_payload)
            if tool_call.response_payload is not None
            else None,
            latency_ms=tool_call.latency_ms,
            status=tool_call.status.value,
            error_message=scrub_secrets(tool_call.error_message) if tool_call.error_message is not None else None,
            attempt_number=tool_call.attempt_number,
            is_retry=tool_call.is_retry,
        )
        session.add(tc_row)
        await session.commit()
        await session.refresh(tc_row)
        return tc_row

    async def finalize_run(
        self,
        session: AsyncSession,
        *,
        run_id: str,
        status: RunStatus,
        actual_intent: Optional[str] = None,
        actual_tool: Optional[str] = None,
        actual_arguments: Optional[dict[str, Any]] = None,
        actual_answer: Optional[str] = None,
        actual_outcome: Optional[str] = None,
        retry_succeeded: Optional[bool] = None,
        total_latency_ms: Optional[float] = None,
        actor: str = "system",
    ) -> AgentRun:
        """Transition a created/running run into a terminal immutable state."""
        if status.value not in TERMINAL_RUN_STATUSES:
            raise InvalidRunStateError(
                f"Finalization requires a terminal status ({', '.join(sorted(TERMINAL_RUN_STATUSES))})."
            )

        run = await session.scalar(select(AgentRun).where(AgentRun.run_id == run_id))
        if run is None:
            raise RunNotFoundError(f"AgentRun '{run_id}' not found.")
        if run.status in TERMINAL_RUN_STATUSES:
            raise TraceImmutableError(
                f"AgentRun '{run_id}' is already finalized ({run.status}) and immutable."
            )

        prev_status = run.status
        if actual_intent is not None:
            run.actual_intent = scrub_secrets(actual_intent)
        if actual_tool is not None:
            run.actual_tool = scrub_secrets(actual_tool)
        if actual_arguments is not None:
            run.actual_arguments = sanitize_mapping(actual_arguments)
        if actual_answer is not None:
            run.actual_answer = scrub_secrets(actual_answer)
        if actual_outcome is not None:
            run.actual_outcome = scrub_secrets(actual_outcome)
        if retry_succeeded is not None:
            run.retry_succeeded = retry_succeeded
        if total_latency_ms is not None:
            run.total_latency_ms = total_latency_ms

        run.status = status.value
        run.completed_at = utc_now()

        await self._audit.record_change(
            session,
            entity_type="agent_run",
            entity_id=run.run_id,
            change_type="finalize",
            actor=actor,
            previous_value={"status": prev_status},
            new_value={"status": run.status},
            commit=False,
        )

        await session.commit()
        return await self.get_run_detail(session, run.run_id)

    async def get_run_detail(self, session: AsyncSession, run_id: str) -> AgentRun:
        """Retrieve an AgentRun with its agent, ordered trace steps, tool calls, and evaluations."""
        stmt = (
            select(AgentRun)
            .execution_options(populate_existing=True)
            .options(
                selectinload(AgentRun.agent),
                selectinload(AgentRun.steps),
                selectinload(AgentRun.tool_calls),
                selectinload(AgentRun.evaluations).selectinload(Evaluation.hallucination_findings),
                selectinload(AgentRun.evaluations).selectinload(Evaluation.artifacts),
                selectinload(AgentRun.hallucination_findings),
            )
            .where(AgentRun.run_id == run_id)
        )
        run = await session.scalar(stmt)
        if run is None:
            raise RunNotFoundError(f"AgentRun '{run_id}' not found.")
        return run

    async def list_runs(
        self,
        session: AsyncSession,
        *,
        agent_id: Optional[str] = None,
        agent_name: Optional[str] = None,
        agent_version: Optional[str] = None,
        status: Optional[str] = None,
        search: Optional[str] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[AgentRun], int]:
        """Filter and paginate AgentRun records."""
        conditions = []
        if status:
            conditions.append(AgentRun.status == status)
        if search:
            term = f"%{search.strip()}%"
            conditions.append(
                or_(
                    AgentRun.run_id.ilike(term),
                    AgentRun.task.ilike(term),
                    AgentRun.actual_answer.ilike(term),
                )
            )
        if start_date:
            conditions.append(AgentRun.created_at >= start_date)
        if end_date:
            conditions.append(AgentRun.created_at <= end_date)

        need_agent_join = bool(agent_id or agent_name or agent_version)
        count_stmt = select(func.count(AgentRun.id))
        query_stmt = select(AgentRun).options(
            selectinload(AgentRun.agent),
            selectinload(AgentRun.steps),
            selectinload(AgentRun.tool_calls),
            selectinload(AgentRun.evaluations),
        )

        if need_agent_join:
            count_stmt = count_stmt.join(Agent, AgentRun.agent_id == Agent.id)
            query_stmt = query_stmt.join(Agent, AgentRun.agent_id == Agent.id)
            if agent_id:
                conditions.append(Agent.agent_id == agent_id)
            if agent_name:
                conditions.append(Agent.agent_name == agent_name)
            if agent_version:
                conditions.append(Agent.agent_version == agent_version)

        if conditions:
            count_stmt = count_stmt.where(*conditions)
            query_stmt = query_stmt.where(*conditions)

        total = int((await session.scalar(count_stmt)) or 0)
        offset = (page - 1) * page_size
        query_stmt = (
            query_stmt.order_by(AgentRun.created_at.desc(), AgentRun.id.desc())
            .offset(offset)
            .limit(page_size)
        )
        items = list((await session.scalars(query_stmt)).all())
        return items, total
