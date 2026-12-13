"""Tests for all 13 ORM models, seeded evaluation_configs, constraints, and logging."""

import json
import logging
import uuid

import pytest
from sqlalchemy import inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import JsonLogFormatter
from app.core.security import sanitize_mapping, scrub_secrets
from app.models import (
    Agent,
    AgentRun,
    AgentStep,
    AuditLog,
    BenchmarkDataset,
    BenchmarkDatasetItem,
    Evaluation,
    EvaluationArtifact,
    EvaluationConfig,
    EvaluationRun,
    HallucinationFinding,
    HumanReview,
    ToolCall,
)


async def test_all_13_tables_created(db_session: AsyncSession) -> None:
    conn = await db_session.connection()
    table_names = await conn.run_sync(lambda sync_conn: set(inspect(sync_conn).get_table_names()))
    expected = {
        "agents",
        "agent_runs",
        "agent_steps",
        "tool_calls",
        "evaluations",
        "hallucination_findings",
        "benchmark_datasets",
        "benchmark_dataset_items",
        "evaluation_runs",
        "human_reviews",
        "evaluation_configs",
        "evaluation_artifacts",
        "audit_logs",
    }
    assert expected.issubset(table_names)


async def test_seed_creates_evaluation_configs(db_session: AsyncSession) -> None:
    rows = (await db_session.scalars(select(EvaluationConfig))).all()
    by_type = {row.evaluator_type: row for row in rows}
    assert set(by_type.keys()) == {"rule_based", "deepeval", "ragas"}
    assert by_type["rule_based"].is_enabled is True
    assert by_type["rule_based"].pass_threshold == 0.75
    assert by_type["deepeval"].timeout_seconds == 30.0
    assert by_type["ragas"].max_retries == 2


async def test_full_relational_graph_and_artifacts(db_session: AsyncSession) -> None:
    agent = Agent(
        agent_id=str(uuid.uuid4()),
        agent_name="weather-agent",
        agent_version="v1",
        description="Weather lookup agent",
    )
    dataset = BenchmarkDataset(
        dataset_id=str(uuid.uuid4()),
        dataset_name="weather-bench",
        dataset_version="1.0",
        description="Core weather tasks",
    )
    db_session.add_all([agent, dataset])
    await db_session.flush()

    item = BenchmarkDatasetItem(
        item_id=str(uuid.uuid4()),
        dataset_id=dataset.id,
        task="What is the weather in Hyderabad?",
        expected_intent="Get Weather",
        expected_tool="weather_tool",
        expected_arguments={"city": "Hyderabad"},
        expected_answer="Hyderabad is 30C and sunny.",
        expected_outcome="success",
    )
    db_session.add(item)
    await db_session.flush()

    eval_run = EvaluationRun(
        evaluation_run_id=str(uuid.uuid4()),
        dataset_id=dataset.id,
        agent_id=agent.id,
        average_score=0.95,
        pass_rate=100.0,
        status="completed",
        total_items=1,
        completed_items=1,
    )
    run = AgentRun(
        run_id=str(uuid.uuid4()),
        agent_id=agent.id,
        dataset_item_id=item.id,
        task=item.task,
        expected_intent="Get Weather",
        actual_intent="Get Weather",
        expected_tool="weather_tool",
        actual_tool="weather_tool",
        expected_arguments={"city": "Hyderabad"},
        actual_arguments={"city": "Hyderabad"},
        expected_answer=item.expected_answer,
        actual_answer="Current weather in Hyderabad is 30C and sunny.",
        status="completed",
        retry_count=0,
        total_latency_ms=42.5,
    )
    db_session.add_all([eval_run, run])
    await db_session.flush()

    step = AgentStep(
        step_id=str(uuid.uuid4()),
        run_id=run.id,
        sequence_order=1,
        step_type="tool_call",
        input_payload={"city": "Hyderabad"},
        output_payload={"temp_c": 30},
        latency_ms=15.0,
        status="success",
    )
    db_session.add(step)
    await db_session.flush()

    tool_call = ToolCall(
        tool_call_id=str(uuid.uuid4()),
        run_id=run.id,
        step_id=step.id,
        tool_name="weather_tool",
        expected_tool_name="weather_tool",
        arguments={"city": "Hyderabad"},
        expected_arguments={"city": "Hyderabad"},
        response_payload={"temp_c": 30},
        latency_ms=15.0,
        status="success",
        attempt_number=1,
        is_retry=False,
    )
    evaluation = Evaluation(
        evaluation_id=str(uuid.uuid4()),
        run_id=run.id,
        evaluation_run_id=eval_run.id,
        evaluator_type="rule_based",
        metric_name="tool_selection",
        score=1.0,
        status="pass",
        match_classification="Match",
        explanation="Selected expected tool weather_tool.",
        execution_time_ms=1.2,
    )
    db_session.add_all([tool_call, evaluation])
    await db_session.flush()

    finding = HallucinationFinding(
        finding_id=str(uuid.uuid4()),
        run_id=run.id,
        evaluation_id=evaluation.id,
        category="Unsupported Claim",
        severity="low",
        explanation="Example finding",
    )
    artifact = EvaluationArtifact(
        artifact_id=str(uuid.uuid4()),
        run_id=run.id,
        evaluation_id=evaluation.id,
        evaluator_type="rule_based",
        artifact_type="raw_output",
        raw_output={"raw_score": 1.0},
        evaluator_metadata={"engine": "v1"},
        debug_info={"matched_rules": ["exact_tool_name"]},
    )
    review = HumanReview(
        review_id=str(uuid.uuid4()),
        evaluation_id=evaluation.id,
        run_id=run.id,
        review_status="Correct",
        reviewer="qa-lead",
        review_notes="Verified trace and tool call.",
    )
    db_session.add_all([finding, artifact, review])
    await db_session.commit()

    fetched_artifact = await db_session.scalar(
        select(EvaluationArtifact).where(EvaluationArtifact.run_id == run.id)
    )
    assert fetched_artifact is not None
    assert fetched_artifact.raw_output == {"raw_score": 1.0}
    assert fetched_artifact.debug_info == {"matched_rules": ["exact_tool_name"]}


async def test_unique_agent_name_version_and_immutable_audit_log(
    db_session: AsyncSession,
) -> None:
    db_session.add(
        Agent(agent_id=str(uuid.uuid4()), agent_name="dup-agent", agent_version="v1")
    )
    await db_session.flush()
    db_session.add(
        Agent(agent_id=str(uuid.uuid4()), agent_name="dup-agent", agent_version="v1")
    )
    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()

    audit = AuditLog(
        entity_type="evaluation_config",
        entity_id="rule_based",
        change_type="update",
        actor="admin",
        previous_value={"pass_threshold": 0.75},
        new_value={"pass_threshold": 0.8},
    )
    db_session.add(audit)
    await db_session.commit()
    audit_id = audit.id

    loaded = await db_session.scalar(select(AuditLog).where(AuditLog.id == audit_id))
    assert loaded is not None
    loaded.actor = "tampered"
    with pytest.raises(PermissionError, match="immutable"):
        await db_session.flush()
    await db_session.rollback()


def test_structured_json_logging_and_secret_scrubbing() -> None:
    assert "[REDACTED]" in scrub_secrets("Authorization: Bearer secret-jwt-123")
    assert "[REDACTED_KEY]" in scrub_secrets("sk-mySecretOpenAIKey9876543210")
    cleaned = sanitize_mapping({"api_key": "sk-1234567890abcdef", "evaluator": "deepeval"})
    assert cleaned["api_key"] == "[REDACTED]"
    assert cleaned["evaluator"] == "deepeval"

    formatter = JsonLogFormatter()
    rec = logging.LogRecord(
        name="app.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="Testing sk-secretKey1234567890",
        args=(),
        exc_info=None,
    )
    rec.api_key = "sk-shouldNotAppear"
    parsed = json.loads(formatter.format(rec))
    assert "sk-secretKey1234567890" not in parsed["message"]
    assert parsed["context"]["api_key"] == "[REDACTED]"
