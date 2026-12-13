"""Tests for Phase 3 Run Tracking, Replayable Traces, Tool Calls, Enums, and Immutability."""

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent_run import AgentRun
from app.models.agent_step import AgentStep
from app.models.tool_call import ToolCall


async def _register_weather_agent(client: httpx.AsyncClient, version: str = "v1") -> str:
    resp = await client.post(
        "/api/v1/agents",
        json={"agent_name": "weather-agent", "agent_version": version},
    )
    assert resp.status_code == 201
    return resp.json()["agent_id"]


async def test_single_shot_run_with_replayable_trace_and_tool_calls(
    client: httpx.AsyncClient,
) -> None:
    agent_id = await _register_weather_agent(client, "v1")

    run_resp = await client.post(
        "/api/v1/runs",
        json={
            "agent_id": agent_id,
            "task": "What is the weather in Hyderabad?",
            "expected_intent": "Get Weather",
            "actual_intent": "Get Weather",
            "expected_tool": "weather_tool",
            "actual_tool": "weather_tool",
            "expected_arguments": {"city": "Hyderabad"},
            "actual_arguments": {"city": "Hyderabad"},
            "expected_answer": "Hyderabad is 30C and clear.",
            "actual_answer": "The current weather in Hyderabad is 30C and clear.",
            "status": "completed",
            "retry_succeeded": True,
            "steps": [
                {"step_type": "user_task", "sequence_order": 1, "input_payload": {"prompt": "What is the weather in Hyderabad?"}, "latency_ms": 1.0},
                {"step_type": "reasoning", "sequence_order": 2, "output_payload": {"intent": "Get Weather"}, "latency_ms": 5.0},
                {"step_type": "tool_selection", "sequence_order": 3, "output_payload": {"tool": "weather_tool"}, "latency_ms": 2.0},
                {"step_type": "tool_call", "sequence_order": 4, "input_payload": {"city": "Hyderabad", "api_key": "sk-secret1234567890"}, "latency_ms": 15.0, "status": "timeout"},
                {"step_type": "retry", "sequence_order": 5, "input_payload": {"attempt": 2}, "latency_ms": 10.0},
                {"step_type": "tool_response", "sequence_order": 6, "output_payload": {"temp_c": 30}, "latency_ms": 12.0},
                {"step_type": "final_answer", "sequence_order": 7, "output_payload": {"answer": "The current weather in Hyderabad is 30C and clear."}, "latency_ms": 4.0},
            ],
            "tool_calls": [
                {
                    "tool_name": "weather_tool",
                    "status": "timeout",
                    "arguments": {"city": "Hyderabad"},
                    "latency_ms": 15.0,
                    "error_message": "Upstream timeout",
                    "attempt_number": 1,
                    "is_retry": False,
                    "step_sequence_order": 4,
                },
                {
                    "tool_name": "weather_tool",
                    "status": "retry_recovered",
                    "arguments": {"city": "Hyderabad"},
                    "response_payload": {"temp_c": 30},
                    "latency_ms": 12.0,
                    "attempt_number": 2,
                    "is_retry": True,
                    "step_sequence_order": 6,
                },
            ],
        },
    )
    assert run_resp.status_code == 201
    run_data = run_resp.json()
    run_id = run_data["run_id"]
    assert run_data["status"] == "completed"
    assert run_data["retry_count"] == 1
    assert run_data["retry_succeeded"] is True
    assert run_data["is_trace_immutable"] is True
    assert len(run_data["steps"]) == 7
    assert len(run_data["tool_calls"]) == 2
    # Secret inside step payload was scrubbed
    assert run_data["steps"][3]["input_payload"]["api_key"] == "[REDACTED]"

    trace_resp = await client.get(f"/api/v1/runs/{run_id}/trace")
    assert trace_resp.status_code == 200
    trace = trace_resp.json()
    assert trace["is_immutable"] is True
    assert [s["sequence_order"] for s in trace["steps"]] == [1, 2, 3, 4, 5, 6, 7]
    assert [s["step_type"] for s in trace["steps"]] == [
        "user_task",
        "reasoning",
        "tool_selection",
        "tool_call",
        "retry",
        "tool_response",
        "final_answer",
    ]


async def test_incremental_run_lifecycle_and_trace_immutability_enforcement(
    client: httpx.AsyncClient,
    db_session: AsyncSession,
) -> None:
    agent_id = await _register_weather_agent(client, "v2")

    # 1. Create run in 'created' state
    create_resp = await client.post(
        "/api/v1/runs",
        json={
            "agent_id": agent_id,
            "task": "Check CPU usage",
            "status": "created",
        },
    )
    assert create_resp.status_code == 201
    run_id = create_resp.json()["run_id"]
    assert create_resp.json()["is_trace_immutable"] is False

    # 2. Append step -> transitions run to 'running'
    step_resp = await client.post(
        f"/api/v1/runs/{run_id}/steps",
        json={"step_type": "user_task", "input_payload": {"prompt": "Check CPU usage"}},
    )
    assert step_resp.status_code == 201
    step_id = step_resp.json()["step_id"]

    # 3. Record tool call linked to step_id
    tc_resp = await client.post(
        f"/api/v1/runs/{run_id}/tool-calls",
        json={
            "tool_name": "metrics_tool",
            "status": "success",
            "arguments": {"host": "prod-1"},
            "latency_ms": 8.5,
            "step_id": step_id,
        },
    )
    assert tc_resp.status_code == 201

    # 4. Finalize run -> 'completed' (locks trace)
    complete_resp = await client.post(
        f"/api/v1/runs/{run_id}/complete",
        json={
            "status": "completed",
            "actual_tool": "metrics_tool",
            "actual_answer": "CPU is 24%.",
            "total_latency_ms": 20.0,
        },
    )
    assert complete_resp.status_code == 200
    assert complete_resp.json()["status"] == "completed"
    assert complete_resp.json()["is_trace_immutable"] is True

    # 5. Completed traces reject any new steps, tool calls, or re-finalization (409 Conflict)
    blocked_step = await client.post(
        f"/api/v1/runs/{run_id}/steps",
        json={"step_type": "reasoning"},
    )
    blocked_tc = await client.post(
        f"/api/v1/runs/{run_id}/tool-calls",
        json={"tool_name": "metrics_tool", "status": "success"},
    )
    blocked_complete = await client.post(
        f"/api/v1/runs/{run_id}/complete",
        json={"status": "failed"},
    )
    assert blocked_step.status_code == 409
    assert blocked_tc.status_code == 409
    assert blocked_complete.status_code == 409

    # 6. ORM-level immutability prevents updating finalized AgentRun, AgentStep, or ToolCall
    run_row = await db_session.scalar(select(AgentRun).where(AgentRun.run_id == run_id))
    step_row = await db_session.scalar(select(AgentStep).where(AgentStep.step_id == step_id))
    tc_row = await db_session.scalar(select(ToolCall).where(ToolCall.run_id == run_row.id))  # type: ignore[union-attr]
    assert run_row and step_row and tc_row

    run_row.task = "Tampered task"
    with pytest.raises(PermissionError, match="immutable"):
        await db_session.flush()
    await db_session.rollback()

    step_row = await db_session.scalar(select(AgentStep).where(AgentStep.step_id == step_id))
    assert step_row is not None
    step_row.status = "tampered"
    with pytest.raises(PermissionError, match="immutable"):
        await db_session.flush()
    await db_session.rollback()

    tc_row = await db_session.scalar(select(ToolCall).where(ToolCall.tool_call_id == tc_resp.json()["tool_call_id"]))
    assert tc_row is not None
    tc_row.tool_name = "tampered_tool"
    with pytest.raises(PermissionError, match="immutable"):
        await db_session.flush()
    await db_session.rollback()


async def test_invalid_enums_rejected_with_422_and_run_filters_work(
    client: httpx.AsyncClient,
) -> None:
    agent_id = await _register_weather_agent(client, "v3")

    bad_status = await client.post(
        "/api/v1/runs",
        json={"agent_id": agent_id, "task": "Bad status", "status": "unknown_status"},
    )
    assert bad_status.status_code == 422

    bad_step = await client.post(
        "/api/v1/runs",
        json={
            "agent_id": agent_id,
            "task": "Bad step",
            "steps": [{"step_type": "invalid_step_type"}],
        },
    )
    assert bad_step.status_code == 422

    await client.post(
        "/api/v1/runs",
        json={"agent_name": "weather-agent", "agent_version": "v3", "task": "Run A", "status": "completed"},
    )
    await client.post(
        "/api/v1/runs",
        json={"agent_name": "weather-agent", "agent_version": "v3", "task": "Run B", "status": "failed"},
    )

    by_status = await client.get(
        "/api/v1/runs",
        params={"agent_name": "weather-agent", "agent_version": "v3", "status": "failed"},
    )
    assert by_status.status_code == 200
    assert by_status.json()["total"] == 1
    assert by_status.json()["items"][0]["task"] == "Run B"
