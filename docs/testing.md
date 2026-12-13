# Testing & Quality Verification Guide

This document describes the automated test architecture, coverage results, security verification, concurrency benchmarks, and end-to-end UI validation for the **Agent Evaluation Platform**.

---

## 1. Test Pyramid & Scope

| Layer | Framework | Location | Count | Focus |
| :--- | :--- | :--- | :--- | :--- |
| **Backend Unit, Integration, Security & Concurrency** | `pytest` + `pytest-asyncio` + `pytest-cov` | `backend/tests/` | **41 tests** | ORM schema & immutability, evaluators (`RuleBased`, `DeepEval`, `RAGAS`), trace lifecycle, analytics & deltas, negative boundaries, secret redaction, 10 & 50 concurrent benchmarks, full API lifecycle |
| **Frontend Component & Workflow** | `Vitest` + React Testing Library + `jsdom` | `frontend/src/test/` | **4 tests** | Overview KPIs, side-by-side `RuleBased` / `DeepEval` / `RAGAS` comparison, Human Review modal overrides, Trace Explorer step replay, Hallucination Analytics, Benchmark rates, Version deltas |
| **Live Full-Stack Browser E2E** | `Playwright` (`@playwright/test`) | `frontend/e2e/` | **1 test** | Live FastAPI + SQLite + Vite UI lifecycle (`Agent -> Dataset -> Benchmark -> Evaluation -> Trace Explorer -> Leaderboard -> Human Review`) |

---

## 2. Running Tests

### Backend Tests & Coverage Report

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v --cov=app --cov-report=term-missing --cov-report=html
```

- HTML coverage report output: `backend/htmlcov/index.html`
- Uses isolated temporary SQLite databases per test via [conftest.py](../backend/tests/conftest.py) with `EVALUATOR_MODE=mock` for zero-cost deterministic execution.

### Frontend Build & Component Tests

```powershell
cd frontend
npm run build
npm test
```

### Live Full-Stack Playwright E2E Validation

With the backend running on `http://127.0.0.1:8000` and frontend running on `http://127.0.0.1:5173`:

```powershell
cd frontend
npm run test:e2e
```

---

## 3. Verified Backend Test Suites

- **Models, Logging & Seeding** ([test_models.py](../backend/tests/test_models.py)): Verifies all 14 database tables, seeded `evaluation_configs`, foreign keys/relationships, immutable `audit_logs`, and JSON log scrubbing.
- **Health & Readiness** ([test_health.py](../backend/tests/test_health.py)): Verifies `GET /health` and `GET /ready` including `503` degraded responses when evaluators are disabled or DB checks fail.
- **Agent Registry & Traces** ([test_agents.py](../backend/tests/test_agents.py), [test_runs_traces.py](../backend/tests/test_runs_traces.py)): Verifies version registration (`409` on duplicate), replayable trace timelines, tool call recording, and finalized trace immutability.
- **Evaluation Engine, DeepEval & RAGAS** ([test_evaluations.py](../backend/tests/test_evaluations.py), [test_evaluators_integration.py](../backend/tests/test_evaluators_integration.py)): Verifies `RuleBasedEvaluator` (8 metrics), `DeepEvalEvaluator` (5 metrics), `RagasEvaluator` (4 metrics), offline `mock` mode, live mode API-key validation + SDK integration, retry/timeout handling, linked `hallucination_findings`, `evaluation_artifacts`, and `GET /api/v1/evaluations/compare/{run_id}`.
- **Analytics, Leaderboard & Human Reviews** ([test_analytics_leaderboard.py](../backend/tests/test_analytics_leaderboard.py), [test_reviews.py](../backend/tests/test_reviews.py)): Verifies configurable metric weighting, `score_delta` / `accuracy_delta` / `hallucination_delta` version comparisons, snapshots, tool/retry metrics, hallucination breakdowns, and human score overrides.
- **Benchmarks & E2E Lifecycle** ([test_benchmarks.py](../backend/tests/test_benchmarks.py), [test_e2e_lifecycle.py](../backend/tests/test_e2e_lifecycle.py)): Verifies benchmark runs tracking `agent_version`, `dataset_version`, `evaluation_config_version`, `passed_items`, `failed_items`, `skipped_items`, and complete cross-API state propagation.
- **Negative Boundaries** ([test_negative_validation.py](../backend/tests/test_negative_validation.py)): Verifies HTTP `400`/`404`/`409`/`422`/`503` handling across invalid agent versions, invalid dataset versions/uploads, invalid human review statuses/scores, invalid benchmark/evaluator configs, unregistered evaluators, and empty `evaluation_configs`.
- **Security & Secret Redaction** ([test_security.py](../backend/tests/test_security.py)): Verifies recursive sanitization of sensitive keys (`api_key`, `authorization`, `password`, `secret`, `access_token`), regex scrubbing of `Bearer` tokens and `sk-...` keys, and zero credential persistence in `AgentRun`, `AgentStep`, `ToolCall`, `AuditLog`, `Evaluation`, and `EvaluationArtifact` (`raw_output`, `error_debug`).
- **Concurrency & Dataset Integrity** ([test_concurrency_and_dataset_integrity.py](../backend/tests/test_concurrency_and_dataset_integrity.py)): Verifies **10** and **50** concurrent benchmark runs under SQLite WAL mode with unique `evaluation_run_id` persistence, plus dataset upload/export round-trip fidelity and immutable versioning.

---

## 4. Measured Coverage Summary (Phase 9)

Latest observed backend test run (`pytest -v --cov=app --cov-report=term-missing --cov-report=html`):

- **Tests Passed:** `41 / 41` (`0` failed, `0` skipped) in `80.67s`
- **Total Backend Statement Coverage:** **94%** (`3,078` statements, `200` missed)
- Key module coverage:
  - `app/evaluation/engine.py`: **100%**
  - `app/core/security.py`: **100%**
  - `app/db/seed.py`: **100%**
  - `app/api/v1/{agents,analytics,audit,benchmarks,reviews,router}.py`: **100%**
  - `app/evaluation/ragas_adapter.py`: **98%**
  - `app/evaluation/deepeval_adapter.py`: **97%**
  - `app/evaluation/base.py`: **97%**
  - `app/evaluation/rule_based.py`: **94%**
  - `app/services/benchmark_service.py`: **94%**
  - `app/services/analytics_service.py`: **92%**
  - `app/services/run_trace_service.py`: **91%**
