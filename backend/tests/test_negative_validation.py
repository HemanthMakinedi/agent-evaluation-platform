"""Phase 9 negative validation and boundary tests."""

import uuid

from sqlalchemy import delete

from app.evaluation.engine import EvaluationEngine
from app.models.evaluation_config import EvaluationConfig
from app.services.agent_service import AgentRegistryService
from app.services.run_trace_service import RunTraceService


async def test_negative_agent_versions_and_missing_targets(client) -> None:
    bad_blank = await client.post(
        "/api/v1/agents",
        json={"agent_name": "", "agent_version": "1.0.0"},
    )
    assert bad_blank.status_code == 422

    bad_ver = await client.post(
        "/api/v1/agents",
        json={"agent_name": "neg-agent", "agent_version": ""},
    )
    assert bad_ver.status_code == 422

    ok = await client.post(
        "/api/v1/agents",
        json={"agent_name": "neg-agent", "agent_version": "1.0.0"},
    )
    assert ok.status_code == 201

    dup = await client.post(
        "/api/v1/agents",
        json={"agent_name": "neg-agent", "agent_version": "1.0.0"},
    )
    assert dup.status_code == 409

    missing_get = await client.get("/api/v1/agents/does-not-exist")
    assert missing_get.status_code == 404

    missing_cmp = await client.get(
        "/api/v1/leaderboard/compare",
        params={
            "agent_name": "neg-agent",
            "base_version": "1.0.0",
            "target_version": "9.9.9",
        },
    )
    assert missing_cmp.status_code == 404


async def test_negative_dataset_versions_and_payloads(client) -> None:
    bad_ver = await client.post(
        "/api/v1/datasets",
        json={"dataset_name": "neg-ds", "dataset_version": "", "items": []},
    )
    assert bad_ver.status_code == 422

    created = await client.post(
        "/api/v1/datasets",
        json={"dataset_name": "neg-ds", "dataset_version": "1.0.0", "items": []},
    )
    assert created.status_code == 201

    dup_ver = await client.post(
        "/api/v1/datasets",
        json={"dataset_name": "neg-ds", "dataset_version": "1.0.0", "items": []},
    )
    assert dup_ver.status_code == 409

    bad_upload = await client.post(
        "/api/v1/datasets/upload",
        json={"dataset_name": "neg-ds", "cases": [{"expected_tool": "weather_tool"}]},
    )
    assert bad_upload.status_code == 400

    assert (await client.get("/api/v1/datasets/unknown-ds")).status_code == 404
    assert (await client.get("/api/v1/datasets/unknown-ds/export")).status_code == 404
    assert (
        await client.put("/api/v1/datasets/unknown-ds", json={"description": "x"})
    ).status_code == 404


async def test_negative_review_statuses_and_scores(client) -> None:
    bad_status = await client.post(
        "/api/v1/reviews",
        json={
            "evaluation_id": "any-eval-id",
            "review_status": "Approved",
            "reviewer": "qa",
        },
    )
    assert bad_status.status_code == 422

    bad_score = await client.post(
        "/api/v1/reviews",
        json={
            "evaluation_id": "any-eval-id",
            "review_status": "Correct",
            "reviewer": "qa",
            "human_score": 1.5,
        },
    )
    assert bad_score.status_code == 422

    missing_eval = await client.post(
        "/api/v1/reviews",
        json={
            "evaluation_id": "nonexistent-eval-uuid",
            "review_status": "Correct",
            "reviewer": "qa",
        },
    )
    assert missing_eval.status_code == 404


async def test_negative_benchmark_and_evaluator_configurations(client) -> None:
    ag = (
        await client.post(
            "/api/v1/agents",
            json={"agent_name": "bench-neg", "agent_version": "1.0.0"},
        )
    ).json()
    empty_ds = (
        await client.post(
            "/api/v1/datasets",
            json={"dataset_name": "empty-ds", "dataset_version": "1.0.0", "items": []},
        )
    ).json()
    valid_ds = (
        await client.post(
            "/api/v1/datasets",
            json={
                "dataset_name": "valid-neg-ds",
                "dataset_version": "1.0.0",
                "items": [{"task": "Ping"}],
            },
        )
    ).json()

    # Running benchmark on empty 0-item dataset -> 400
    empty_bench = await client.post(
        "/api/v1/benchmarks/run",
        json={"dataset_id": empty_ds["dataset_id"], "agent_id": ag["agent_id"]},
    )
    assert empty_bench.status_code == 400

    # Unknown dataset / agent / benchmark run -> 404
    assert (
        await client.post(
            "/api/v1/benchmarks/run",
            json={"dataset_id": "missing-ds", "agent_id": ag["agent_id"]},
        )
    ).status_code == 404
    assert (
        await client.post(
            "/api/v1/benchmarks/run",
            json={"dataset_id": valid_ds["dataset_id"], "agent_id": "missing-ag"},
        )
    ).status_code == 404
    assert (await client.get("/api/v1/benchmarks/runs/missing-run")).status_code == 404

    # Invalid evaluation config bounds -> 422; unknown evaluator config -> 404
    bad_cfg = await client.put(
        "/api/v1/evaluations/configs/rule_based",
        json={"pass_threshold": 2.0, "timeout_seconds": -5},
    )
    assert bad_cfg.status_code == 422

    missing_cfg = await client.put(
        "/api/v1/evaluations/configs/unknown_eval",
        json={"is_enabled": False},
    )
    assert missing_cfg.status_code == 404


async def test_missing_evaluator_and_missing_configs_handled_gracefully(
    client, db_session
) -> None:
    ag = await AgentRegistryService().register_agent(
        db_session, agent_name="cfg-edge", agent_version="1.0.0"
    )
    run_resp = await client.post(
        "/api/v1/runs",
        json={
            "agent_id": ag.agent_id,
            "task": "Ping service",
            "expected_answer": "pong",
            "actual_answer": "pong",
            "status": "completed",
        },
    )
    assert run_resp.status_code == 201
    run_id = run_resp.json()["run_id"]

    # Request unregistered evaluator_type -> returns [] safely without crashing
    unreg_resp = await client.post(
        f"/api/v1/evaluations/run/{run_id}",
        json={"evaluator_types": ["unregistered_evaluator"]},
    )
    assert unreg_resp.status_code == 200
    assert unreg_resp.json() == []

    # Config pointing to unregistered evaluator -> skipped safely
    db_session.add(
        EvaluationConfig(
            evaluator_type="ghost_evaluator",
            is_enabled=True,
            pass_threshold=0.75,
            partial_threshold=0.45,
            timeout_seconds=10.0,
            max_retries=0,
        )
    )
    await db_session.commit()

    ghost_resp = await client.post(
        f"/api/v1/evaluations/run/{run_id}",
        json={"evaluator_types": ["ghost_evaluator"]},
    )
    assert ghost_resp.status_code == 200
    assert ghost_resp.json() == []

    # Delete all evaluation_configs -> readiness returns 503 and evaluate_run returns []
    await db_session.execute(delete(EvaluationConfig))
    await db_session.commit()

    ready_resp = await client.get("/ready")
    assert ready_resp.status_code == 503

    empty_eval_resp = await client.post(f"/api/v1/evaluations/run/{run_id}")
    assert empty_eval_resp.status_code == 200
    assert empty_eval_resp.json() == []

    # Engine direct invocation with 0 configs returns empty list cleanly
    run_model = await RunTraceService().get_run_detail(db_session, run_id)
    run_obj = await EvaluationEngine().evaluate_run(db_session, run_model)
    assert run_obj == []
    _ = uuid.uuid4()
