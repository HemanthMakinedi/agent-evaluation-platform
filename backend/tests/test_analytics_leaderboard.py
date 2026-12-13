"""Tests for Phase 5 AnalyticsService, Leaderboard, Version Comparison, Metric Weighting, and Snapshots."""

import httpx


async def _seed_agent_and_runs(client: httpx.AsyncClient) -> dict[str, str]:
    v1 = (
        await client.post(
            "/api/v1/agents",
            json={"agent_name": "weather-agent", "agent_version": "v1"},
        )
    ).json()["agent_id"]
    v2 = (
        await client.post(
            "/api/v1/agents",
            json={"agent_name": "weather-agent", "agent_version": "v2"},
        )
    ).json()["agent_id"]

    # v1: bad tool, wrong answer with fabricated number, timeout + retry failure
    r_v1 = (
        await client.post(
            "/api/v1/runs",
            json={
                "agent_id": v1,
                "task": "What is the weather in Hyderabad?",
                "expected_intent": "Get Weather",
                "actual_intent": "Calculate",
                "expected_tool": "weather_tool",
                "actual_tool": "calculator_tool",
                "expected_arguments": {"city": "Hyderabad"},
                "actual_arguments": {"expr": "1+1"},
                "expected_answer": "Hyderabad is 30C and sunny.",
                "actual_answer": "999 degrees in Mars.",
                "status": "failed",
                "retry_succeeded": False,
                "total_latency_ms": 50.0,
                "tool_calls": [
                    {
                        "tool_name": "calculator_tool",
                        "status": "timeout",
                        "latency_ms": 30.0,
                        "attempt_number": 1,
                        "is_retry": False,
                    },
                    {
                        "tool_name": "calculator_tool",
                        "status": "failure",
                        "latency_ms": 20.0,
                        "attempt_number": 2,
                        "is_retry": True,
                    },
                ],
            },
        )
    ).json()["run_id"]

    # v2: accurate tool, recovered after retry, accurate answer
    r_v2 = (
        await client.post(
            "/api/v1/runs",
            json={
                "agent_id": v2,
                "task": "What is the weather in Hyderabad?",
                "expected_intent": "Get Weather",
                "actual_intent": "Get Weather",
                "expected_tool": "weather_tool",
                "actual_tool": "weather_tool",
                "expected_arguments": {"city": "Hyderabad"},
                "actual_arguments": {"city": "Hyderabad"},
                "expected_answer": "Hyderabad is 30C and sunny.",
                "actual_answer": "Hyderabad is 30C and sunny.",
                "status": "completed",
                "retry_succeeded": True,
                "total_latency_ms": 24.0,
                "tool_calls": [
                    {
                        "tool_name": "weather_tool",
                        "status": "rate_limit",
                        "latency_ms": 10.0,
                        "attempt_number": 1,
                        "is_retry": False,
                    },
                    {
                        "tool_name": "weather_tool",
                        "status": "retry_recovered",
                        "latency_ms": 14.0,
                        "attempt_number": 2,
                        "is_retry": True,
                    },
                ],
            },
        )
    ).json()["run_id"]

    return {"v1_agent": v1, "v2_agent": v2, "v1_run": r_v1, "v2_run": r_v2}


async def test_leaderboard_and_version_comparison_deltas(
    client: httpx.AsyncClient,
) -> None:
    await _seed_agent_and_runs(client)

    lb_resp = await client.get("/api/v1/leaderboard")
    assert lb_resp.status_code == 200
    lb = lb_resp.json()
    assert len(lb) == 2
    assert lb[0]["rank"] == 1
    assert lb[0]["agent_version"] == "v2"
    assert lb[1]["agent_version"] == "v1"
    assert lb[0]["average_score"] > lb[1]["average_score"]
    assert lb[0]["hallucination_rate_percent"] == 0.0
    assert lb[1]["hallucination_rate_percent"] == 100.0

    cmp_resp = await client.get(
        "/api/v1/leaderboard/compare",
        params={
            "agent_name": "weather-agent",
            "base_version": "v1",
            "target_version": "v2",
        },
    )
    assert cmp_resp.status_code == 200
    cmp_data = cmp_resp.json()
    assert cmp_data["verdict"] == "improved"
    assert cmp_data["score_delta"] > 0
    assert cmp_data["accuracy_delta"] > 0
    assert cmp_data["tool_accuracy_delta"] == 100.0
    assert cmp_data["hallucination_delta"] == -100.0
    assert cmp_data["completion_rate_delta"] == 100.0


async def test_metric_weighting_in_evaluation_configs_affects_weighted_scores(
    client: httpx.AsyncClient,
) -> None:
    agent_id = (
        await client.post(
            "/api/v1/agents",
            json={"agent_name": "weighted-agent", "agent_version": "v1"},
        )
    ).json()["agent_id"]

    # Create a run where tool_selection = 1.0, answer_accuracy = 0.0
    await client.post(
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
            "expected_answer": "Hyderabad is 30C and sunny.",
            "actual_answer": "",
            "status": "completed",
        },
    )

    before = (await client.get("/api/v1/metrics/overview")).json()
    assert before["average_score"] == before["unweighted_average_score"]

    # Heavily weight answer_accuracy (which scored 0.0) -> weighted average must drop!
    cfg_resp = await client.put(
        "/api/v1/evaluations/configs/rule_based",
        json={
            "metric_weights": {"answer_accuracy": 10.0, "tool_selection": 0.5},
            "actor": "eval-architect",
        },
    )
    assert cfg_resp.status_code == 200
    assert cfg_resp.json()["metric_weights"]["answer_accuracy"] == 10.0

    after = (await client.get("/api/v1/metrics/overview")).json()
    assert after["average_score"] < after["unweighted_average_score"]


async def test_overview_tools_hallucinations_observability_and_snapshots(
    client: httpx.AsyncClient,
) -> None:
    await _seed_agent_and_runs(client)

    ov = (await client.get("/api/v1/metrics/overview")).json()
    assert ov["total_runs"] == 2
    assert ov["evaluation_count"] == 34
    assert ov["evaluation_failures"] >= 1
    assert ov["evaluation_timeouts"] == 0
    assert ov["average_evaluation_duration_ms"] >= 0.0
    assert {item["evaluator_type"] for item in ov["evaluator_latency"]} == {
        "rule_based",
        "deepeval",
        "ragas",
    }
    assert ov["evaluations_per_agent"]["weather-agent:v1"] == 17
    assert ov["evaluations_per_agent"]["weather-agent:v2"] == 17

    tools = (await client.get("/api/v1/metrics/tools")).json()
    assert tools["total_tool_calls"] == 4
    assert tools["timeout_count"] == 1
    assert tools["rate_limit_count"] == 1
    assert tools["retry_recovered_count"] == 1
    assert tools["tool_availability_percent"] == 25.0
    assert tools["retried_runs"] == 2
    assert tools["retry_success_rate_percent"] == 50.0
    assert len(tools["by_tool"]) == 2

    hall = (await client.get("/api/v1/metrics/hallucinations")).json()
    assert hall["total_findings"] >= 3
    assert hall["runs_with_hallucinations"] == 1
    assert hall["hallucination_rate_percent"] == 50.0
    assert "Tool Misuse" in hall["by_category"]
    assert hall["hallucinations_per_agent"]["weather-agent:v1"] >= 3

    # Persist snapshots for leaderboard, agent, and dataset
    for snap_type, scope in [
        ("leaderboard", "global"),
        ("agent", "weather-agent:v2"),
        ("dataset", "global"),
    ]:
        snap_resp = await client.post(
            "/api/v1/metrics/snapshots",
            json={"snapshot_type": snap_type, "scope_key": scope},
        )
        assert snap_resp.status_code == 201
        assert snap_resp.json()["snapshot_type"] == snap_type

    snaps = (await client.get("/api/v1/metrics/snapshots")).json()
    assert len(snaps) == 3
