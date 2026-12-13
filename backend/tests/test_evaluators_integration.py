"""Phase 6 integration tests for DeepEvalEvaluator, RagasEvaluator, artifacts, and comparison."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.core.config import Settings
from app.evaluation.base import (
    EvaluationContext,
    EvaluationResult,
    StepSnapshot,
    ToolCallSnapshot,
)
from app.evaluation.deepeval_adapter import DeepEvalEvaluator
from app.evaluation.ragas_adapter import RagasEvaluator
from app.models.enums import EvaluationStatus


def _sample_context(*, hallucinated: bool = False) -> EvaluationContext:
    actual_answer = (
        "The weather in Hyderabad is 999C with 888 km/h purple winds."
        if hallucinated
        else "The weather in Hyderabad is 29C and sunny with light winds."
    )
    return EvaluationContext(
        run_id="run-phase6-unit",
        task="What is the weather in Hyderabad?",
        expected_intent="get_weather",
        actual_intent="get_weather",
        expected_tool="weather_tool",
        actual_tool="weather_tool",
        expected_arguments={"city": "Hyderabad"},
        actual_arguments={"city": "Hyderabad"},
        expected_answer="Hyderabad weather is 29C and sunny.",
        actual_answer=actual_answer,
        expected_outcome="success",
        actual_outcome="success",
        retrieved_contexts=[
            "Hyderabad forecast: temperature 29C, sky sunny, winds light."
        ],
        status="completed",
        retry_count=0,
        retry_succeeded=None,
        total_latency_ms=110.0,
        steps=[
            StepSnapshot(
                sequence_order=1,
                step_type="user_task",
                input_payload={"task": "What is the weather in Hyderabad?"},
                output_payload=None,
                latency_ms=5.0,
                status="success",
            )
        ],
        tool_calls=[
            ToolCallSnapshot(
                tool_name="weather_tool",
                expected_tool_name="weather_tool",
                arguments={"city": "Hyderabad"},
                expected_arguments={"city": "Hyderabad"},
                response_payload={"temp_c": 29, "condition": "sunny"},
                latency_ms=45.0,
                status="success",
                error_message=None,
                attempt_number=1,
                is_retry=False,
            )
        ],
        pass_threshold=0.75,
        partial_threshold=0.45,
        config_payload={"mode": "mock"},
    )


async def test_deepeval_offline_accurate_and_hallucinated(test_settings: Settings) -> None:
    evaluator = DeepEvalEvaluator(settings=test_settings)

    good_results = await evaluator.evaluate(_sample_context(hallucinated=False))
    by_name = {res.metric_name: res for res in good_results}
    assert set(by_name.keys()) == {
        "deepeval_answer_relevancy",
        "deepeval_faithfulness",
        "deepeval_hallucination",
        "deepeval_context_precision",
        "deepeval_context_recall",
    }
    assert by_name["deepeval_faithfulness"].score >= 0.75
    assert by_name["deepeval_hallucination"].score >= 0.75
    assert by_name["deepeval_faithfulness"].metadata["mode"] == "mock"

    bad_results = await evaluator.evaluate(_sample_context(hallucinated=True))
    bad_by_name = {res.metric_name: res for res in bad_results}
    assert bad_by_name["deepeval_hallucination"].hallucinations
    assert bad_by_name["deepeval_faithfulness"].score < by_name["deepeval_faithfulness"].score


async def test_ragas_offline_accurate_and_hallucinated(test_settings: Settings) -> None:
    evaluator = RagasEvaluator(settings=test_settings)

    good_results = await evaluator.evaluate(_sample_context(hallucinated=False))
    by_name = {res.metric_name: res for res in good_results}
    assert set(by_name.keys()) == {
        "ragas_faithfulness",
        "ragas_context_relevance",
        "ragas_answer_correctness",
        "ragas_context_precision",
    }
    assert by_name["ragas_faithfulness"].score >= 0.75
    assert by_name["ragas_answer_correctness"].metadata["sdk"] == "ragas"

    bad_results = await evaluator.evaluate(_sample_context(hallucinated=True))
    bad_by_name = {res.metric_name: res for res in bad_results}
    assert bad_by_name["ragas_faithfulness"].hallucinations
    assert bad_by_name["ragas_answer_correctness"].score < by_name["ragas_answer_correctness"].score


async def test_live_mode_requires_api_key_and_supports_live_runner(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    no_key_settings = Settings(evaluator_mode="live", eval_llm_api_key="")
    deepeval_no_key = DeepEvalEvaluator(settings=no_key_settings)
    ragas_no_key = RagasEvaluator(settings=no_key_settings)

    ctx = EvaluationContext(
        run_id="run-live",
        task="What is the weather in Hyderabad?",
        expected_intent="get_weather",
        actual_intent="get_weather",
        expected_tool="weather_tool",
        actual_tool="weather_tool",
        expected_arguments={"city": "Hyderabad"},
        actual_arguments={"city": "Hyderabad"},
        expected_answer="29C and sunny",
        actual_answer="29C and sunny",
        expected_outcome="success",
        actual_outcome="success",
        retrieved_contexts=["29C and sunny in Hyderabad"],
        status="completed",
        retry_count=0,
        retry_succeeded=None,
        total_latency_ms=50.0,
        steps=[],
        tool_calls=[],
        config_payload={"mode": "live"},
    )

    with pytest.raises(RuntimeError, match="EVAL_LLM_API_KEY"):
        await deepeval_no_key.evaluate(ctx)
    with pytest.raises(RuntimeError, match="EVAL_LLM_API_KEY"):
        await ragas_no_key.evaluate(ctx)

    live_settings = Settings(
        evaluator_mode="live",
        eval_llm_api_key="sk-test-secret",
        eval_llm_model="gpt-4o-mini",
    )

    class _FakeDeepEvalMetric:
        def __init__(self, **kwargs):
            # HallucinationMetric receives threshold = 1.0 - pass_threshold (0.25)
            is_hallucination = kwargs.get("threshold", 1.0) <= 0.3
            self.score = 0.1 if is_hallucination else 0.92
            self.reason = "Mocked live judge output."
            self.success = True

        async def a_measure(self, _test_case):
            return self.score

    for attr in (
        "AnswerRelevancyMetric",
        "FaithfulnessMetric",
        "HallucinationMetric",
        "ContextualPrecisionMetric",
        "ContextualRecallMetric",
    ):
        monkeypatch.setattr(f"app.evaluation.deepeval_adapter.{attr}", _FakeDeepEvalMetric)

    de_live = await DeepEvalEvaluator(settings=live_settings).evaluate(ctx)
    assert len(de_live) == 5
    assert all(item.metadata["mode"] == "live" for item in de_live)
    assert de_live[2].metric_name == "deepeval_hallucination"
    assert de_live[2].score == pytest.approx(0.9)

    class _FakeRagasMetric:
        def __init__(self, **_kwargs):
            pass

        async def ascore(self, **_kwargs):
            return SimpleNamespace(value=0.91, reason="Mocked RAGAS live score")

    monkeypatch.setattr("app.evaluation.ragas_adapter.llm_factory", lambda *a, **k: object())
    for attr in ("Faithfulness", "ContextRelevance", "AnswerCorrectness", "ContextPrecision"):
        monkeypatch.setattr(f"app.evaluation.ragas_adapter.{attr}", _FakeRagasMetric)

    ragas_live = await RagasEvaluator(settings=live_settings).evaluate(ctx)
    assert len(ragas_live) == 4
    assert all(item.metadata["mode"] == "live" for item in ragas_live)
    assert ragas_live[0].score == pytest.approx(0.91)


async def test_api_run_persists_all_evaluators_artifacts_and_comparison(client) -> None:
    agent_resp = await client.post(
        "/api/v1/agents",
        json={"agent_name": "compare-agent", "agent_version": "1.0.0"},
    )
    assert agent_resp.status_code == 201
    agent_id = agent_resp.json()["agent_id"]

    run_resp = await client.post(
        "/api/v1/runs",
        json={
            "agent_id": agent_id,
            "task": "What is the weather in Hyderabad?",
            "expected_intent": "get_weather",
            "actual_intent": "get_weather",
            "expected_tool": "weather_tool",
            "actual_tool": "weather_tool",
            "expected_arguments": {"city": "Hyderabad"},
            "actual_arguments": {"city": "Hyderabad"},
            "expected_answer": "Hyderabad temperature is 29C and sunny.",
            "actual_answer": "Hyderabad temperature is 29C and sunny.",
            "expected_outcome": "success",
            "actual_outcome": "success",
            "retrieved_contexts": ["Hyderabad weather report: 29C, sunny sky."],
            "status": "completed",
            "steps": [
                {"step_type": "user_task", "input_payload": {"task": "Weather in Hyderabad"}, "latency_ms": 10},
                {"step_type": "final_answer", "output_payload": {"answer": "29C and sunny"}, "latency_ms": 20},
            ],
            "tool_calls": [
                {
                    "tool_name": "weather_tool",
                    "expected_tool_name": "weather_tool",
                    "arguments": {"city": "Hyderabad"},
                    "expected_arguments": {"city": "Hyderabad"},
                    "response_payload": {"temp": "29C", "sky": "sunny"},
                    "status": "success",
                    "latency_ms": 30,
                }
            ],
        },
    )
    assert run_resp.status_code == 201
    run_id = run_resp.json()["run_id"]

    eval_resp = await client.get(f"/api/v1/evaluations?run_id={run_id}&page_size=50")
    assert eval_resp.status_code == 200
    eval_items = eval_resp.json()["items"]
    evaluator_types = {item["evaluator_type"] for item in eval_items}
    assert evaluator_types == {"rule_based", "deepeval", "ragas"}

    # Verify raw_output artifacts exist for each evaluator with metrics and metadata
    artifacts_by_eval_type = {}
    for item in eval_items:
        for art in item["artifacts"]:
            artifacts_by_eval_type.setdefault(art["evaluator_type"], []).append(art)
    assert set(artifacts_by_eval_type.keys()) == {"rule_based", "deepeval", "ragas"}
    deepeval_art = artifacts_by_eval_type["deepeval"][0]
    assert deepeval_art["evaluator_metadata"]["mode"] == "mock"
    assert len(deepeval_art["raw_output"]["metrics"]) == 5

    # Verify cross-evaluator comparison endpoint
    comp_resp = await client.get(f"/api/v1/evaluations/compare/{run_id}")
    assert comp_resp.status_code == 200
    comp = comp_resp.json()
    assert comp["run_id"] == run_id
    group_map = {g["evaluator_type"]: g for g in comp["evaluators"]}
    assert set(group_map.keys()) == {"rule_based", "deepeval", "ragas"}
    assert len(group_map["rule_based"]["metrics"]) == 8
    assert len(group_map["deepeval"]["metrics"]) == 5
    assert len(group_map["ragas"]["metrics"]) == 4
    assert comp["score_spread"] is not None
