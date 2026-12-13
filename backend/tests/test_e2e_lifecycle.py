"""Phase 8 end-to-end backend lifecycle integration tests."""


async def test_complete_agent_dataset_benchmark_eval_leaderboard_review_lifecycle(
    client,
) -> None:
    # 1. Agent Registration (v1 and v2)
    v1_resp = await client.post(
        "/api/v1/agents",
        json={
            "agent_name": "lifecycle-agent",
            "agent_version": "1.0.0",
            "description": "Baseline v1",
        },
    )
    assert v1_resp.status_code == 201
    v1 = v1_resp.json()

    v2_resp = await client.post(
        "/api/v1/agents",
        json={
            "agent_name": "lifecycle-agent",
            "agent_version": "2.0.0",
            "description": "Improved v2",
        },
    )
    assert v2_resp.status_code == 201
    v2 = v2_resp.json()

    # 2. Dataset Creation & Export
    ds_resp = await client.post(
        "/api/v1/datasets",
        json={
            "dataset_name": "e2e-suite",
            "dataset_version": "1.0.0",
            "description": "End-to-end lifecycle validation cases",
            "items": [
                {
                    "task": "What is the weather in Hyderabad?",
                    "expected_intent": "get_weather",
                    "expected_tool": "weather_tool",
                    "expected_arguments": {"city": "Hyderabad"},
                    "expected_answer": "Hyderabad weather is 29C and sunny.",
                    "reference_contexts": ["Hyderabad weather is 29C and sunny."],
                },
                {
                    "task": "Check invoice 501 total",
                    "expected_intent": "get_invoice",
                    "expected_tool": "invoice_tool",
                    "expected_arguments": {"invoice_id": "501"},
                    "expected_answer": "Invoice 501 total is 180 USD.",
                    "reference_contexts": ["Invoice 501 total is 180 USD."],
                },
            ],
        },
    )
    assert ds_resp.status_code == 201
    dataset = ds_resp.json()

    # 3. Execute Benchmarks for v1 (degraded) and v2 (accurate)
    bench_v1 = (
        await client.post(
            "/api/v1/benchmarks/run",
            json={
                "dataset_id": dataset["dataset_id"],
                "agent_id": v1["agent_id"],
                "simulation_profile": "degraded",
            },
        )
    ).json()
    assert bench_v1["agent_version"] == "1.0.0"
    assert bench_v1["dataset_version"] == "1.0.0"
    assert bench_v1["failed_items"] == 2

    bench_v2 = (
        await client.post(
            "/api/v1/benchmarks/run",
            json={
                "dataset_id": dataset["dataset_id"],
                "agent_id": v2["agent_id"],
                "simulation_profile": "accurate",
            },
        )
    ).json()
    assert bench_v2["agent_version"] == "2.0.0"
    assert bench_v2["passed_items"] == 2
    assert bench_v2["pass_rate"] == 100.0

    # 4. Inspect Trace Explorer payload (steps, tool calls, evaluations, artifacts)
    runs_v2 = (
        await client.get(
            "/api/v1/runs",
            params={"agent_name": "lifecycle-agent", "agent_version": "2.0.0"},
        )
    ).json()["items"]
    assert len(runs_v2) == 2
    sample_run_id = runs_v2[0]["run_id"]

    trace = (await client.get(f"/api/v1/runs/{sample_run_id}/trace")).json()
    assert len(trace["steps"]) == 4
    assert len(trace["tool_calls"]) == 1
    assert len(trace["evaluations"]) == 17
    artifact_types = {
        art["evaluator_type"]
        for ev in trace["evaluations"]
        for art in ev["artifacts"]
    }
    assert artifact_types == {"rule_based", "deepeval", "ragas"}

    # 5. Verify Evaluator Comparison Integrity (RuleBased vs DeepEval vs RAGAS)
    comp = (await client.get(f"/api/v1/evaluations/compare/{sample_run_id}")).json()
    assert {g["evaluator_type"] for g in comp["evaluators"]} == {
        "rule_based",
        "deepeval",
        "ragas",
    }

    # 6. Leaderboard & Version Comparison Deltas
    leaderboard = (
        await client.get("/api/v1/leaderboard", params={"agent_name": "lifecycle-agent"})
    ).json()
    assert len(leaderboard) == 2
    assert leaderboard[0]["agent_version"] == "2.0.0"
    assert leaderboard[1]["agent_version"] == "1.0.0"

    delta_before = (
        await client.get(
            "/api/v1/leaderboard/compare",
            params={
                "agent_name": "lifecycle-agent",
                "base_version": "1.0.0",
                "target_version": "2.0.0",
            },
        )
    ).json()
    assert delta_before["verdict"] == "improved"
    assert delta_before["score_delta"] > 0
    assert delta_before["accuracy_delta"] > 0
    assert delta_before["hallucination_delta"] <= 0

    # Run a degraded benchmark on v2 and verify leaderboard/delta dynamically update
    await client.post(
        "/api/v1/benchmarks/run",
        json={
            "dataset_id": dataset["dataset_id"],
            "agent_id": v2["agent_id"],
            "simulation_profile": "degraded",
        },
    )
    delta_after = (
        await client.get(
            "/api/v1/leaderboard/compare",
            params={
                "agent_name": "lifecycle-agent",
                "base_version": "1.0.0",
                "target_version": "2.0.0",
            },
        )
    ).json()
    assert delta_after["target"]["average_score"] < delta_before["target"]["average_score"]
    assert delta_after["score_delta"] < delta_before["score_delta"]

    # 7. Human Review Submission & Cross-API Propagation
    eval_to_review = trace["evaluations"][0]
    review_resp = await client.post(
        "/api/v1/reviews",
        json={
            "evaluation_id": eval_to_review["evaluation_id"],
            "review_status": "Incorrect",
            "reviewer": "lead_reviewer",
            "human_score": 0.45,
            "override_reason": "Policy verification mismatch",
            "review_notes": "Audited in Phase 8 E2E lifecycle.",
        },
    )
    assert review_resp.status_code == 201

    reviews_list = (
        await client.get("/api/v1/reviews", params={"review_status": "Incorrect"})
    ).json()
    assert reviews_list["total"] == 1
    assert reviews_list["items"][0]["human_score"] == 0.45

    overview = (await client.get("/api/v1/metrics/overview")).json()
    assert overview["human_reviews"]["total"] == 1
    assert overview["human_reviews"]["incorrect"] == 1
    assert overview["human_reviews"]["overrides"] == 1
