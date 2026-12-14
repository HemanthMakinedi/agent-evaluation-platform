"""Phase 9 security tests verifying credential redaction across traces, audits, and artifacts."""

import pytest
from sqlalchemy import select

from app.core.config import Settings
from app.core.security import REDACTED_VALUE, sanitize_mapping, scrub_secrets
from app.evaluation.base import BaseEvaluator, EvaluationContext
from app.evaluation.engine import EvaluationEngine
from app.evaluation.registry import EvaluatorRegistry
from app.models.audit_log import AuditLog
from app.models.evaluation import Evaluation
from app.models.evaluation_artifact import EvaluationArtifact
from app.services.agent_service import AgentRegistryService
from app.services.run_trace_service import RunTraceService


class _SecretLeakingFailingEvaluator(BaseEvaluator):
    evaluator_type = "rule_based"

    async def evaluate(self, context: EvaluationContext):
        raise RuntimeError(
            "Upstream auth error: api_key sk-secret1234567890abcdef and Bearer secret-bearer-xyz"
        )


def test_secret_sanitization_redacts_nested_lists_and_keys() -> None:
    raw = {
        "api_key": "sk-live-secret-9999999999",
        "headers": {"Authorization": "Bearer supersecret.jwt.token"},
        "nested_list": [
            {"password": "pw123", "note": "Used key sk-abcdef1234567890"},
            "Bearer another-token-abc",
        ],
    }
    cleaned = sanitize_mapping(raw)
    serialized = str(cleaned)

    assert "sk-live-secret-9999999999" not in serialized
    assert "supersecret.jwt.token" not in serialized
    assert "pw123" not in serialized
    assert "sk-abcdef1234567890" not in serialized
    assert "another-token-abc" not in serialized
    assert cleaned["api_key"] == REDACTED_VALUE
    assert cleaned["headers"]["Authorization"] == REDACTED_VALUE


async def test_api_keys_and_secrets_never_persist_in_runs_audits_or_artifacts(
    client, db_session
) -> None:
    secret_key = "sk-proj-verysecret1234567890"
    secret_bearer = "Bearer topsecret-jwt-987654"

    ag = (
        await client.post(
            "/api/v1/agents",
            json={"agent_name": "sec-agent", "agent_version": "1.0.0"},
        )
    ).json()

    run_resp = await client.post(
        "/api/v1/runs",
        json={
            "agent_id": ag["agent_id"],
            "task": f"Fetch data using {secret_bearer}",
            "expected_tool": "secure_http_tool",
            "actual_tool": "secure_http_tool",
            "expected_arguments": {"api_key": secret_key, "endpoint": "/v1/data"},
            "actual_arguments": {"api_key": secret_key, "endpoint": "/v1/data"},
            "expected_answer": "Data fetched cleanly.",
            "actual_answer": f"Response returned with {secret_key}",
            "retrieved_contexts": [f"Context header {secret_bearer}"],
            "status": "completed",
            "steps": [
                {
                    "step_type": "tool_call",
                    "sequence_order": 1,
                    "input_payload": {"authorization": secret_bearer, "api_key": secret_key},
                    "output_payload": {"access_token": "tok-123456", "status": "ok"},
                    "latency_ms": 12.0,
                    "status": "success",
                }
            ],
            "tool_calls": [
                {
                    "tool_name": "secure_http_tool",
                    "status": "success",
                    "arguments": {"api_key": secret_key},
                    "response_payload": {"secret": "hidden-pw", "items": [f"{secret_key}"]},
                    "error_message": f"Retried with {secret_bearer}",
                    "latency_ms": 12.0,
                    "step_sequence_order": 1,
                }
            ],
        },
    )
    assert run_resp.status_code == 201
    run_payload = str(run_resp.json())
    assert secret_key not in run_payload
    assert "topsecret-jwt-987654" not in run_payload
    assert "tok-123456" not in run_payload
    assert "hidden-pw" not in run_payload

    # Check persisted Evaluations, Artifacts, and AuditLogs never hold raw secrets
    evals = (await db_session.scalars(select(Evaluation))).all()
    artifacts = (await db_session.scalars(select(EvaluationArtifact))).all()
    audits = (await db_session.scalars(select(AuditLog))).all()
    assert len(artifacts) == 3

    for table_dump in (str([e.explanation for e in evals]), str([a.raw_output for a in artifacts]), str([l.new_value for l in audits])):
        assert secret_key not in table_dump
        assert "topsecret-jwt-987654" not in table_dump
        assert "tok-123456" not in table_dump
        assert "hidden-pw" not in table_dump


async def test_failed_evaluator_error_artifact_redacts_api_keys(db_session) -> None:
    ag = await AgentRegistryService().register_agent(
        db_session, agent_name="err-sec-agent", agent_version="1.0.0"
    )
    run = await RunTraceService().create_run(
        db_session,
        agent_id=ag.agent_id,
        task="Trigger upstream evaluator error",
        expected_answer="ok",
        actual_answer="ok",
    )

    engine = EvaluationEngine(
        registry=EvaluatorRegistry(
            initial={"rule_based": _SecretLeakingFailingEvaluator()},
            settings=Settings(evaluator_mode="mock"),
        ),
        backoff_base_seconds=0.0,
    )
    evals = await engine.evaluate_run(db_session, run, evaluator_types=["rule_based"])
    assert len(evals) == 1
    assert "sk-secret1234567890abcdef" not in evals[0].explanation
    assert "secret-bearer-xyz" not in evals[0].explanation

    error_artifacts = (
        await db_session.scalars(
            select(EvaluationArtifact).where(
                EvaluationArtifact.evaluation_id == evals[0].id
            )
        )
    ).all()
    assert len(error_artifacts) == 1
    raw_dump = str(error_artifacts[0].raw_output)
    assert "sk-secret1234567890abcdef" not in raw_dump
    assert "secret-bearer-xyz" not in raw_dump
    assert "[REDACTED" in raw_dump
    _ = scrub_secrets


def test_secret_sanitization_covers_provider_tokens_and_inline_assignments() -> None:
    raw = {
        "headers": {"X-API-Key": "header-secret", "Cookie": "session=abc"},
        "metadata": {
            "note": "api_key=inline-secret and password: inline-password",
            "github": "ghp_abcdefghijklmnopqrstuvwxyz123456",
            "google": "AIza0123456789012345678901234567890123",
        },
        "safe": "ordinary text",
    }
    cleaned = sanitize_mapping(raw)
    serialized = str(cleaned)
    for secret in (
        "header-secret",
        "session=abc",
        "inline-secret",
        "inline-password",
        "ghp_abcdefghijklmnopqrstuvwxyz123456",
        "AIza0123456789012345678901234567890123",
    ):
        assert secret not in serialized
    assert cleaned["safe"] == "ordinary text"
