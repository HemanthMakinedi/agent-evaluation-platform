"""Tests for Phase 5 HumanReviewService and automated vs human review separation."""

import httpx


async def test_human_review_workflow_and_override_metrics(
    client: httpx.AsyncClient,
) -> None:
    agent_id = (
        await client.post(
            "/api/v1/agents",
            json={"agent_name": "review-agent", "agent_version": "v1"},
        )
    ).json()["agent_id"]

    run_data = (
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
                "actual_answer": "Hyderabad is 30C and sunny.",
                "status": "completed",
            },
        )
    ).json()

    evals = {e["metric_name"]: e for e in run_data["evaluations"]}
    acc_eval = evals["answer_accuracy"]
    tool_eval = evals["tool_selection"]
    rel_eval = evals["answer_relevance"]

    # 1. Confirm automated verdict as Correct
    r1 = await client.post(
        "/api/v1/reviews",
        json={
            "evaluation_id": tool_eval["evaluation_id"],
            "review_status": "Correct",
            "reviewer": "alice",
            "review_notes": "Tool selection verified.",
        },
    )
    assert r1.status_code == 201
    assert r1.json()["automated_score"] == tool_eval["score"]
    assert r1.json()["human_score"] is None

    # 2. Override automated verdict as Incorrect with human_score & override_reason
    r2 = await client.post(
        "/api/v1/reviews",
        json={
            "evaluation_id": acc_eval["evaluation_id"],
            "review_status": "Incorrect",
            "reviewer": "bob",
            "human_score": 0.4,
            "override_reason": "Missed humidity details required by policy.",
            "review_notes": "Needs stricter check.",
        },
    )
    assert r2.status_code == 201
    assert r2.json()["automated_score"] == acc_eval["score"]
    assert r2.json()["human_score"] == 0.4
    assert r2.json()["override_reason"] == "Missed humidity details required by policy."

    # 3. Mark one as Needs Review
    r3 = await client.post(
        "/api/v1/reviews",
        json={
            "evaluation_id": rel_eval["evaluation_id"],
            "review_status": "Needs Review",
            "reviewer": "alice",
        },
    )
    assert r3.status_code == 201

    # Filter reviews
    incorrect_list = (
        await client.get("/api/v1/reviews", params={"review_status": "Incorrect"})
    ).json()
    assert incorrect_list["total"] == 1
    assert incorrect_list["items"][0]["reviewer"] == "bob"

    # Verify overview separates Automated Reviews vs Human Reviews
    ov = (await client.get("/api/v1/metrics/overview")).json()
    assert ov["automated_reviews"] == 17
    assert ov["human_reviews"]["total"] == 3
    assert ov["human_reviews"]["correct"] == 1
    assert ov["human_reviews"]["incorrect"] == 1
    assert ov["human_reviews"]["needs_review"] == 1
    assert ov["human_reviews"]["overrides"] == 1
    assert ov["human_reviews"]["agreement_rate_percent"] == 50.0


async def test_human_review_for_unknown_evaluation_returns_404(
    client: httpx.AsyncClient,
) -> None:
    resp = await client.post(
        "/api/v1/reviews",
        json={
            "evaluation_id": "nonexistent-eval-id",
            "review_status": "Correct",
        },
    )
    assert resp.status_code == 404
