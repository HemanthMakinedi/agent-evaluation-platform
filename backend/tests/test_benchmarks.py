"""Phase 6 tests for dataset CRUD/versioning/upload/export and benchmark runner."""


async def test_dataset_upload_versioning_update_and_export(client) -> None:
    # 1. Create initial dataset v1.0.0
    create_resp = await client.post(
        "/api/v1/datasets",
        json={
            "dataset_name": "support-bench",
            "dataset_version": "1.0.0",
            "description": "Initial customer support cases",
            "items": [
                {
                    "task": "What is the weather in Hyderabad?",
                    "expected_intent": "get_weather",
                    "expected_tool": "weather_tool",
                    "expected_arguments": {"city": "Hyderabad"},
                    "expected_answer": "Hyderabad weather is 29C and sunny.",
                    "reference_contexts": ["Hyderabad is 29C and sunny."],
                }
            ],
        },
    )
    assert create_resp.status_code == 201
    v1_ds = create_resp.json()
    assert v1_ds["dataset_version"] == "1.0.0"
    assert v1_ds["item_count"] == 1

    # Duplicate version fails cleanly with 409
    dup_resp = await client.post(
        "/api/v1/datasets",
        json={
            "dataset_name": "support-bench",
            "dataset_version": "1.0.0",
            "items": [],
        },
    )
    assert dup_resp.status_code == 409

    # 2. Upload JSON cases without explicit version -> auto-bumps to 1.0.1
    upload_resp = await client.post(
        "/api/v1/datasets/upload",
        json={
            "dataset_name": "support-bench",
            "description": "Uploaded v1.0.1 cases",
            "cases": [
                {
                    "task": "What is the weather in Hyderabad?",
                    "expected_intent": "get_weather",
                    "expected_tool": "weather_tool",
                    "expected_arguments": {"city": "Hyderabad"},
                    "expected_answer": "Hyderabad weather is 29C and sunny.",
                    "contexts": ["Hyderabad weather report: 29C and sunny."],
                },
                {
                    "task": "Check order 404 status",
                    "expected_intent": "check_order",
                    "expected_tool": "order_lookup_tool",
                    "expected_arguments": {"order_id": "404"},
                    "expected_answer": "Order 404 was delivered yesterday.",
                    "contexts": ["Order 404 delivered yesterday via Express Courier."],
                },
            ],
        },
    )
    assert upload_resp.status_code == 201
    v101_ds = upload_resp.json()
    assert v101_ds["dataset_version"] == "1.0.1"
    assert v101_ds["item_count"] == 2

    # 3. Publish a new version via PUT /{dataset_id}
    update_resp = await client.put(
        f"/api/v1/datasets/{v101_ds['dataset_id']}",
        json={
            "dataset_version": "2.0.0",
            "description": "Major v2 release",
        },
    )
    assert update_resp.status_code == 200
    v2_ds = update_resp.json()
    assert v2_ds["dataset_id"] != v101_ds["dataset_id"]
    assert v2_ds["dataset_version"] == "2.0.0"
    assert v2_ds["item_count"] == 2

    # 4. Export dataset JSON
    export_resp = await client.get(f"/api/v1/datasets/{v2_ds['dataset_id']}/export")
    assert export_resp.status_code == 200
    exported = export_resp.json()
    assert exported["dataset_version"] == "2.0.0"
    assert len(exported["items"]) == 2


async def test_benchmark_runner_version_tracking_and_item_counts(client) -> None:
    # Register two versions of an agent
    a_v1 = (
        await client.post(
            "/api/v1/agents",
            json={"agent_name": "qa-agent", "agent_version": "1.0.0"},
        )
    ).json()
    a_v2 = (
        await client.post(
            "/api/v1/agents",
            json={"agent_name": "qa-agent", "agent_version": "2.0.0"},
        )
    ).json()

    # Register 3-item dataset
    ds = (
        await client.post(
            "/api/v1/datasets",
            json={
                "dataset_name": "qa-core",
                "dataset_version": "1.0.0",
                "items": [
                    {
                        "task": "What is the weather in Hyderabad?",
                        "expected_intent": "get_weather",
                        "expected_tool": "weather_tool",
                        "expected_arguments": {"city": "Hyderabad"},
                        "expected_answer": "Hyderabad is 29C and sunny.",
                        "reference_contexts": ["Hyderabad is 29C and sunny."],
                    },
                    {
                        "task": "Summarize invoice 102",
                        "expected_intent": "get_invoice",
                        "expected_tool": "invoice_tool",
                        "expected_arguments": {"invoice_id": "102"},
                        "expected_answer": "Invoice 102 total is 250 USD paid.",
                        "reference_contexts": ["Invoice 102 total is 250 USD paid."],
                    },
                    {
                        "task": "Reset MFA token",
                        "expected_intent": "reset_mfa",
                        "expected_tool": "mfa_tool",
                        "expected_arguments": {"user": "alice"},
                        "expected_answer": "MFA reset link sent to alice.",
                        "reference_contexts": ["MFA reset link sent to alice."],
                    },
                ],
            },
        )
    ).json()

    # Run benchmark on v1.0.0 with 1 passed, 1 failed (hallucinated override), 1 skipped
    bench_v1_resp = await client.post(
        "/api/v1/benchmarks/run",
        json={
            "dataset_id": ds["dataset_id"],
            "agent_id": a_v1["agent_id"],
            "simulation_profile": "accurate",
            "item_overrides": [
                {
                    "item_index": 1,
                    "actual_intent": "wrong_intent",
                    "actual_tool": "calculator_tool",
                    "actual_arguments": {"expr": "1+1"},
                    "actual_answer": "Unrelated 9999 hallucinated answer",
                    "actual_outcome": "mismatch",
                },
                {
                    "item_index": 2,
                    "skip": True,
                    "skip_reason": "Skipped in v1 run",
                },
            ],
        },
    )
    assert bench_v1_resp.status_code == 201
    bench_v1 = bench_v1_resp.json()
    assert bench_v1["agent_version"] == "1.0.0"
    assert bench_v1["dataset_version"] == "1.0.0"
    assert bench_v1["evaluation_config_version"].startswith("cfg-")
    assert bench_v1["total_items"] == 3
    assert bench_v1["completed_items"] == 2
    assert bench_v1["passed_items"] == 1
    assert bench_v1["failed_items"] == 1
    assert bench_v1["skipped_items"] == 1
    assert bench_v1["tool_accuracy"] == 50.0
    assert bench_v1["pass_rate"] == 50.0
    assert bench_v1["status"] == "completed"

    # Run benchmark on v2.0.0 with all items accurate
    bench_v2_resp = await client.post(
        "/api/v1/benchmarks/run",
        json={
            "dataset_id": ds["dataset_id"],
            "agent_id": a_v2["agent_id"],
            "simulation_profile": "accurate",
        },
    )
    assert bench_v2_resp.status_code == 201
    bench_v2 = bench_v2_resp.json()
    assert bench_v2["passed_items"] == 3
    assert bench_v2["failed_items"] == 0
    assert bench_v2["skipped_items"] == 0
    assert bench_v2["pass_rate"] == 100.0
    assert bench_v2["tool_accuracy"] == 100.0
    assert bench_v2["average_score"] > bench_v1["average_score"]

    # Historical benchmark runs API
    history_resp = await client.get(f"/api/v1/benchmarks/runs?dataset_id={ds['dataset_id']}")
    assert history_resp.status_code == 200
    history = history_resp.json()
    assert len(history) == 2

    detail_resp = await client.get(f"/api/v1/benchmarks/runs/{bench_v1['evaluation_run_id']}")
    assert detail_resp.status_code == 200
    assert detail_resp.json()["evaluation_run_id"] == bench_v1["evaluation_run_id"]


def test_item_index_override_takes_precedence_over_earlier_task_override():
    from types import SimpleNamespace
    from app.services.benchmark_service import BenchmarkService

    item = SimpleNamespace(task="same task")
    task_override = SimpleNamespace(item_index=None, task="same task", marker="task")
    index_override = SimpleNamespace(item_index=2, task=None, marker="index")

    selected = BenchmarkService._match_override(2, item, [task_override, index_override])
    assert selected is index_override
