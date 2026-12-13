"""Phase 9 concurrency (10 & 50 benchmark runs) and dataset integrity tests."""

import asyncio
from pathlib import Path

import pytest
from sqlalchemy import event, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import Settings
from app.db.base import Base
from app.db.seed import seed_initial_data
from app.models.audit_log import AuditLog
from app.models.benchmark import BenchmarkDataset, EvaluationRun
from app.schemas.benchmark import BenchmarkRunCreateRequest, DatasetItemInput
from app.schemas.benchmark import DatasetCreateRequest
from app.services.agent_service import AgentRegistryService
from app.services.benchmark_service import BenchmarkService
from app.services.dataset_service import DatasetService


async def _run_concurrent_benchmarks(tmp_path: Path, count: int) -> None:
    db_file = tmp_path / f"concurrent_{count}.db"
    db_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    engine = create_async_engine(
        db_url,
        connect_args={"check_same_thread": False, "timeout": 30.0},
    )

    @event.listens_for(engine.sync_engine, "connect")
    def _set_sqlite_pragmas(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA busy_timeout=30000")
        cursor.close()

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )

    async with session_factory() as setup_session:
        await seed_initial_data(setup_session, Settings(evaluator_mode="mock"))
        agent = await AgentRegistryService().register_agent(
            setup_session,
            agent_name=f"conc-agent-{count}",
            agent_version="1.0.0",
        )
        dataset = await DatasetService().create_dataset(
            setup_session,
            DatasetCreateRequest(
                dataset_name=f"conc-ds-{count}",
                dataset_version="1.0.0",
                items=[
                    DatasetItemInput(
                        task="What is the weather in Hyderabad?",
                        expected_intent="get_weather",
                        expected_tool="weather_tool",
                        expected_arguments={"city": "Hyderabad"},
                        expected_answer="Hyderabad is 29C and sunny.",
                        reference_contexts=["Hyderabad is 29C and sunny."],
                    )
                ],
            ),
        )

    # Limit concurrent writer contention while dispatching all benchmark coroutines concurrently
    sem = asyncio.Semaphore(5)

    async def _worker() -> str:
        async with sem:
            async with session_factory() as worker_session:
                bench = await BenchmarkService().run_benchmark(
                    worker_session,
                    BenchmarkRunCreateRequest(
                        dataset_id=dataset.dataset_id,
                        agent_id=agent.agent_id,
                        evaluator_types=["rule_based"],
                        simulation_profile="accurate",
                    ),
                )
                return bench.evaluation_run_id

    run_ids = await asyncio.gather(*[_worker() for _ in range(count)])
    assert len(run_ids) == count
    assert len(set(run_ids)) == count

    async with session_factory() as verify_session:
        stored_count = await verify_session.scalar(
            select(func.count(EvaluationRun.id)).where(
                EvaluationRun.dataset_id == dataset.id
            )
        )
        assert int(stored_count or 0) == count
        rows = (
            await verify_session.scalars(
                select(EvaluationRun).where(EvaluationRun.dataset_id == dataset.id)
            )
        ).all()
        assert all(r.status == "completed" and r.passed_items == 1 for r in rows)

    await engine.dispose()


async def test_10_concurrent_benchmark_runs(tmp_path: Path) -> None:
    await _run_concurrent_benchmarks(tmp_path, 10)


async def test_50_concurrent_benchmark_runs(tmp_path: Path) -> None:
    await _run_concurrent_benchmarks(tmp_path, 50)


async def test_dataset_import_export_and_versioning_integrity(
    client, db_session
) -> None:
    # 1. Import (upload) v1.0.0
    upload_v1 = await client.post(
        "/api/v1/datasets/upload",
        json={
            "dataset_name": "integrity-bench",
            "description": "v1 import",
            "cases": [
                {
                    "task": "Translate hello to French",
                    "expected_intent": "translate",
                    "expected_tool": "translate_tool",
                    "expected_arguments": {"lang": "fr"},
                    "expected_answer": "Bonjour",
                    "contexts": ["French greeting is Bonjour."],
                },
                {
                    "task": "Compute 12 * 8",
                    "expected_intent": "math",
                    "expected_tool": "calculator_tool",
                    "expected_arguments": {"a": 12, "b": 8},
                    "expected_answer": "96",
                    "reference_contexts": ["12 * 8 = 96"],
                },
            ],
        },
    )
    assert upload_v1.status_code == 201
    ds_v1 = upload_v1.json()
    assert ds_v1["dataset_version"] == "1.0.0"
    assert ds_v1["item_count"] == 2

    # 2. Export v1 and compare round-trip fidelity
    exp_v1 = (await client.get(f"/api/v1/datasets/{ds_v1['dataset_id']}/export")).json()
    assert exp_v1["dataset_version"] == "1.0.0"
    assert len(exp_v1["items"]) == 2
    assert exp_v1["items"][0]["task"] == "Translate hello to French"
    assert exp_v1["items"][0]["reference_contexts"] == ["French greeting is Bonjour."]
    assert exp_v1["items"][1]["expected_arguments"] == {"a": 12, "b": 8}

    # 3. Auto-bump version via second upload -> 1.0.1 while keeping 1.0.0 immutable
    upload_v2 = await client.post(
        "/api/v1/datasets/upload",
        json={
            "dataset_name": "integrity-bench",
            "description": "v1.0.1 import",
            "cases": [
                {
                    "task": "Single updated case",
                    "expected_answer": "Updated result",
                }
            ],
        },
    )
    assert upload_v2.status_code == 201
    ds_v2 = upload_v2.json()
    assert ds_v2["dataset_id"] != ds_v1["dataset_id"]
    assert ds_v2["dataset_version"] == "1.0.1"
    assert ds_v2["item_count"] == 1

    # Re-fetch v1 and verify its 2 items were untouched
    ds_v1_check = (await client.get(f"/api/v1/datasets/{ds_v1['dataset_id']}")).json()
    assert ds_v1_check["item_count"] == 2
    assert ds_v1_check["dataset_version"] == "1.0.0"

    # Verify audit trail logged creation/upload events for dataset entities
    audits = (
        await db_session.scalars(
            select(AuditLog).where(AuditLog.entity_type == "benchmark_dataset")
        )
    ).all()
    assert len(audits) >= 2
    _ = BenchmarkDataset
