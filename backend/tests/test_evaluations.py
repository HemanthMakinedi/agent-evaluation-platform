"""Tests for Phase 4 BaseEvaluator, EvaluatorRegistry, RuleBasedEvaluator, EvaluationEngine, Hallucinations, and /evaluations APIs."""

import asyncio

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.evaluation.base import BaseEvaluator, EvaluationContext, EvaluationResult
from app.evaluation.engine import EvaluationEngine
from app.evaluation.registry import EvaluatorRegistry
from app.models.enums import EvaluationStatus, MatchClassification
from app.models.evaluation import Evaluation, HallucinationFinding
from app.models.evaluation_artifact import EvaluationArtifact
from app.models.evaluation_config import EvaluationConfig
from app.services.agent_service import AgentRegistryService
from app.services.run_trace_service import RunTraceService


async def _create_agent(client: httpx.AsyncClient, name: str = "eval-agent", version: str = "v1") -> str:
    resp = await client.post(
        "/api/v1/agents",
        json={"agent_name": name, "agent_version": version},
    )
    assert resp.status_code == 201
    return resp.json()["agent_id"]


async def test_completed_run_auto_generates_all_8_rule_based_evaluations_and_artifacts(
    client: httpx.AsyncClient,
    db_session: AsyncSession,
) -> None:
    agent_id = await _create_agent(client)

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
            "expected_answer": "Current weather in Hyderabad is 30C and sunny.",
            "actual_answer": "Current weather in Hyderabad is 30C and sunny.",
            "status": "completed",
            "tool_calls": [
                {
                    "tool_name": "weather_tool",
                    "status": "success",
                    "arguments": {"city": "Hyderabad"},
                    "response_payload": {"temp_c": 30},
                    "latency_ms": 14.0,
                }
            ],
        },
    )
    assert run_resp.status_code == 201
    run_data = run_resp.json()
    run_id = run_data["run_id"]

    metrics = {
        ev["metric_name"]: ev
        for ev in run_data["evaluations"]
        if ev["evaluator_type"] == "rule_based"
    }
    expected_metrics = {
        "intent_match",
        "tool_selection",
        "tool_argument_match",
        "tool_execution_success",
        "retry_effectiveness",
        "answer_accuracy",
        "answer_relevance",
        "answer_completeness",
    }
    assert expected_metrics == set(metrics.keys())
    assert len(run_data["evaluations"]) == 17
    assert run_data["hallucination_findings"] == []

    for name, ev in metrics.items():
        assert ev["status"] == "pass", name
        assert ev["match_classification"] == "Match", name
        assert 0.0 <= ev["confidence_score"] <= 1.0
        assert "expected_value" in ev
        assert "actual_value" in ev
        assert ev["explanation"]

    # Check EvaluationArtifact persisted across all 3 enabled evaluators
    artifacts = (await db_session.scalars(select(EvaluationArtifact))).all()
    assert len(artifacts) == 3
    by_art_type = {art.evaluator_type: art for art in artifacts}
    assert set(by_art_type.keys()) == {"rule_based", "deepeval", "ragas"}
    assert by_art_type["rule_based"].artifact_type == "raw_output"
    assert len(by_art_type["rule_based"].raw_output["metrics"]) == 8

    # Check GET /api/v1/evaluations & GET /api/v1/evaluations/{id}
    list_resp = await client.get(
        "/api/v1/evaluations",
        params={"run_id": run_id, "evaluator_type": "rule_based"},
    )
    assert list_resp.status_code == 200
    assert list_resp.json()["total"] == 8

    one_id = metrics["tool_selection"]["evaluation_id"]
    detail_resp = await client.get(f"/api/v1/evaluations/{one_id}")
    assert detail_resp.status_code == 200
    assert detail_resp.json()["expected_value"] == "weather_tool"
    assert detail_resp.json()["actual_value"] == "weather_tool"


async def test_incremental_run_finalization_triggers_evaluation_and_detects_hallucinations(
    client: httpx.AsyncClient,
    db_session: AsyncSession,
) -> None:
    agent_id = await _create_agent(client, version="v2")

    create_resp = await client.post(
        "/api/v1/runs",
        json={
            "agent_id": agent_id,
            "task": "What is the weather in Hyderabad?",
            "expected_intent": "Get Weather",
            "expected_tool": "weather_tool",
            "expected_arguments": {"city": "Hyderabad"},
            "expected_answer": "Hyderabad weather is 30C and sunny today.",
            "status": "created",
        },
    )
    assert create_resp.status_code == 201
    run_id = create_resp.json()["run_id"]
    assert create_resp.json()["evaluations"] == []

    # Finalize with wrong tool, wrong arguments, wrong intent, and ungrounded fabricated number 999
    fin_resp = await client.post(
        f"/api/v1/runs/{run_id}/complete",
        json={
            "status": "completed",
            "actual_intent": "Calculate Mortgage",
            "actual_tool": "calculator_tool",
            "actual_arguments": {"principal": 100},
            "actual_answer": "999 degrees in Mars.",
        },
    )
    assert fin_resp.status_code == 200
    fin_data = fin_resp.json()
    assert len(fin_data["evaluations"]) == 17
    rb_evals = [e for e in fin_data["evaluations"] if e["evaluator_type"] == "rule_based"]
    assert len(rb_evals) == 8

    by_metric = {e["metric_name"]: e for e in rb_evals}
    assert by_metric["tool_selection"]["score"] == 0.0
    assert by_metric["tool_selection"]["status"] == "fail"
    assert by_metric["tool_selection"]["match_classification"] == "Mismatch"
    assert by_metric["tool_argument_match"]["score"] == 0.0
    assert by_metric["intent_match"]["status"] == "fail"

    # Verify HallucinationFindings are created AND linked to Evaluations
    findings = (await db_session.scalars(select(HallucinationFinding))).all()
    categories = {f.category for f in findings}
    assert "Tool Misuse" in categories
    assert "Reasoning Failure" in categories
    assert "Factual Error" in categories
    assert "Missing Information" in categories
    for f in findings:
        assert f.evaluation_id is not None

    # Verify filter by status=fail on /api/v1/evaluations
    fail_resp = await client.get("/api/v1/evaluations", params={"run_id": run_id, "status": "fail"})
    assert fail_resp.status_code == 200
    assert fail_resp.json()["total"] >= 4


async def test_partial_match_classification_and_retry_effectiveness(
    client: httpx.AsyncClient,
) -> None:
    agent_id = await _create_agent(client, version="v3")

    run_resp = await client.post(
        "/api/v1/runs",
        json={
            "agent_id": agent_id,
            "task": "Book flight to Delhi in economy",
            "expected_intent": "Book Flight",
            "actual_intent": "Book Flight",
            "expected_tool": "flight_tool",
            "actual_tool": "flight_tool",
            "expected_arguments": {"city": "Delhi", "cabin": "economy"},
            "actual_arguments": {"city": "Delhi", "cabin": "business"},
            "expected_answer": "Booked economy flight to Delhi.",
            "actual_answer": "Booked business flight to Delhi.",
            "status": "completed",
            "retry_succeeded": True,
            "tool_calls": [
                {"tool_name": "flight_tool", "status": "rate_limit", "attempt_number": 1, "is_retry": False, "latency_ms": 10.0},
                {"tool_name": "flight_tool", "status": "retry_recovered", "attempt_number": 2, "is_retry": True, "latency_ms": 12.0},
            ],
        },
    )
    assert run_resp.status_code == 201
    by_metric = {e["metric_name"]: e for e in run_resp.json()["evaluations"]}

    # 1 of 2 expected args matched -> 0.5 -> Partial Match
    assert by_metric["tool_argument_match"]["score"] == 0.5
    assert by_metric["tool_argument_match"]["status"] == "partial"
    assert by_metric["tool_argument_match"]["match_classification"] == "Partial Match"

    assert by_metric["retry_effectiveness"]["score"] == 1.0
    assert by_metric["retry_effectiveness"]["status"] == "pass"
    assert by_metric["tool_execution_success"]["status"] == "partial"


async def test_pluggable_evaluator_retries_and_timeout_error_handling(
    db_session: AsyncSession,
) -> None:
    agent = await AgentRegistryService().register_agent(
        db_session,
        agent_name="plugin-agent",
        agent_version="v1",
    )
    run = await RunTraceService().create_run(
        db_session,
        agent_id=agent.agent_id,
        task="Plugin evaluation test",
    )

    class FlakyCustomEvaluator(BaseEvaluator):
        evaluator_type = "rule_based"

        def __init__(self) -> None:
            self.calls = 0

        async def evaluate(self, context: EvaluationContext) -> list[EvaluationResult]:
            self.calls += 1
            if self.calls == 1:
                raise RuntimeError("Transient evaluator error")
            return [
                EvaluationResult(
                    "custom_metric",
                    0.9,
                    EvaluationStatus.PASS,
                    "Recovered on attempt 2",
                    {"attempt": self.calls},
                    expected_value="ok",
                    actual_value="ok",
                    match_classification=MatchClassification.MATCH,
                )
            ]

    flaky = FlakyCustomEvaluator()
    registry = EvaluatorRegistry(initial={"rule_based": flaky})

    async def no_sleep(_d: float) -> None:
        return None

    engine = EvaluationEngine(registry=registry, sleep_fn=no_sleep)
    evals = await engine.evaluate_run(db_session, run, evaluator_types=["rule_based"])
    assert len(evals) == 1
    assert evals[0].metric_name == "custom_metric"
    assert flaky.calls == 2

    # Now test timeout -> produces EvaluationStatus.ERROR + error_debug artifact
    class TimeoutEvaluator(BaseEvaluator):
        evaluator_type = "rule_based"

        async def evaluate(self, context: EvaluationContext) -> list[EvaluationResult]:
            await asyncio.sleep(0.5)
            return []

    cfg = await db_session.scalar(
        select(EvaluationConfig).where(EvaluationConfig.evaluator_type == "rule_based")
    )
    assert cfg is not None
    cfg.timeout_seconds = 0.02
    cfg.max_retries = 0
    await db_session.commit()

    timeout_engine = EvaluationEngine(
        registry=EvaluatorRegistry(initial={"rule_based": TimeoutEvaluator()}),
        sleep_fn=no_sleep,
    )
    err_evals = await timeout_engine.evaluate_run(db_session, run, evaluator_types=["rule_based"])
    assert len(err_evals) == 1
    assert err_evals[0].status == "error"
    assert "timed out" in err_evals[0].explanation

    debug_artifact = await db_session.scalar(
        select(EvaluationArtifact).where(
            EvaluationArtifact.evaluation_id == err_evals[0].id,
            EvaluationArtifact.artifact_type == "error_debug",
        )
    )
    assert debug_artifact is not None
    assert debug_artifact.raw_output["timeout"] is True
