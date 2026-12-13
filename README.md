# Agent Evaluation Platform (Project 2)

> **Executive Summary:** A full-lifecycle **AI Agent Evaluation Studio** built to **evaluate** multi-step AI agents beyond final answer accuracy alone. It captures immutable chronological execution traces (`user_task` → `reasoning` → `tool_selection` → `tool_call` → `retry` → `final_answer`), runs pluggable `RuleBased`, `DeepEval`, and `RAGAS` evaluators side-by-side (`mock` and `live` modes), classifies hallucinations across 5 failure taxonomies, tracks `v1` vs `v2` agent regression deltas (`score_delta`, `accuracy_delta`, `hallucination_delta`), and supports Human Review overrides—verified with **41 passing backend tests at 94% coverage**, **Vitest**, and **Playwright E2E validation**.

A production-style **AI Agent Evaluation Platform** for measuring, tracing, benchmarking, and auditing agent runs beyond final answer accuracy alone. It records and evaluates submitted or benchmark-generated traces; the current benchmark runner simulates execution or accepts caller-supplied overrides rather than invoking external live agent endpoints.

### Problem Statement
Traditional LLM evals only check final response text, masking *why* multi-step agents fail in production: wrong tool selection, malformed parameters, futile retry loops, silent RAG context omissions, or uncalibrated LLM judges. **Agent Evaluation Platform** records immutable chronological step traces and grades intent, tools, retries, semantic grounding, and hallucinations side-by-side across releases.

> **Repository Scope:** Standalone repository for **Project 2 (`agent-evaluation-platform`)**, completely independent of Project 1 (`llmops-platform`) and future Project 3.

---

## Core Lifecycle Capabilities

The platform evaluates every stage of agent execution:

```
User Task -> Reasoning -> Tool Selection -> Tool Call -> Tool Response -> Retry -> Final Answer -> Evaluation -> Human Review
```

- **Full-Lifecycle Evaluation Engine:** Orchestrates pluggable evaluators (`RuleBasedEvaluator`, `DeepEvalEvaluator`, and `RagasEvaluator`) across 17 normalized metrics with configurable weights, thresholds, timeouts, and exponential backoff retries.
- **Offline Mock & Live Judge Modes:** Runs deterministically offline at zero API cost (`EVALUATOR_MODE=mock`) or via live LLM-as-a-judge SDKs (`EVALUATOR_MODE=live`).
- **Side-by-Side Evaluator Comparison:** Compares `RuleBased`, `DeepEval`, and `RAGAS` results, score spread, and persisted artifacts for the same `AgentRun`.
- **Replayable Visual Trace Explorer:** Chronological step timeline with proportional latency waterfall bars, JSON input/output payload inspection, tool call & retry telemetry, step-by-step replay controls, and immutable finalized traces.
- **Hallucination Detection & Analytics:** Classifies findings (`Factual Error`, `Unsupported Claim`, `Tool Misuse`, `Missing Information`, `Reasoning Failure`) across severity levels, agents, datasets, and daily trends.
- **Versioned Benchmark Datasets & Regression Tracking:** Create, bulk upload, auto-version, export, and benchmark datasets against agent versions (`v1` vs `v2`), tracking `pass_rate`, `failure_rate`, `skipped_rate`, `average_score`, `hallucination_rate`, and `evaluation_config_version`.
- **Agent Leaderboard & Version Explorer:** Computes ranked agent performance plus `score_delta`, `accuracy_delta`, and `hallucination_delta` across releases.
- **Human Review Workflow:** Supports `Correct`, `Incorrect`, and `Needs Review` verdicts, `human_score` overrides, `override_reason`, and automated-vs-human agreement tracking.
- **Security & Auditing:** Recursively scrubs API keys, Bearer tokens, and sensitive fields across payloads, logs, error artifacts, and immutable `AuditLog` entries.

---

## Architecture Overview

![Agent Evaluation Platform Architecture](docs/diagrams/architecture.png)

```mermaid
flowchart LR
    UI["React + TypeScript + Recharts Studio"] --> API["FastAPI API Layer"]
    API --> RunTrace["Run & Trace Service"]
    API --> Benchmarks["Dataset & Benchmark Services"]
    API --> Engine["Evaluation Engine (Retries & Timeouts)"]
    API --> Analytics["Analytics & Leaderboard"]
    API --> Reviews["Human Review Service"]
    Engine --> Rule["RuleBased (8 Metrics)"]
    Engine --> DeepEval["DeepEval (5 Metrics)"]
    Engine --> RAGAS["RAGAS (4 Metrics)"]
    RunTrace --> DB[("SQLite Dev / PostgreSQL 16 Prod")]
    Benchmarks --> DB
    Engine --> DB
    Analytics --> DB
    Reviews --> DB
```

---

## Technology Stack

| Layer | Technologies |
| :--- | :--- |
| **Backend** | Python 3.11+, FastAPI, SQLAlchemy 2 (Async), Alembic, Pydantic v2, HTTPX |
| **Evaluation SDKs** | RuleBased Engine, DeepEval (`4.3+`), RAGAS (`0.4+`) |
| **Databases** | SQLite (`aiosqlite` dev/test), PostgreSQL 16 (`psycopg` prod) |
| **Frontend** | React 18, TypeScript, Vite, Tailwind CSS, Recharts, Lucide Icons |
| **Testing** | `pytest`, `pytest-asyncio`, `pytest-cov`, `Vitest`, React Testing Library, `Playwright` |
| **Containers** | Docker, Docker Compose, Nginx |

---

## Quickstart

### 1. Local Development

**Backend:**
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000 --reload
```

**Frontend:**
```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173` for **AgentEval Studio** and `http://localhost:8000/docs` for OpenAPI docs.

### 2. Docker Compose (Backend + Frontend + PostgreSQL)

```bash
cp .env.example .env
docker compose up --build -d
```

Services:
- Frontend (Nginx): `http://localhost:5173`
- Backend API & Swagger UI: `http://localhost:8000/docs`
- PostgreSQL 16: `localhost:5432`

---

## Application Screenshots

### Overview Dashboard
![Overview Dashboard](docs/screenshots/overview-dashboard.png)
*Displays Total Evaluations, Average Score, Hallucination Rate, Tool Accuracy, Completion Rate, Evaluation Trends, Agent Performance Trends, and Evaluator Reliability.*

### Trace Explorer
![Trace Explorer](docs/screenshots/trace-explorer.png)
*Chronological visual step timeline (`user_task` through `evaluation`), proportional latency waterfall bars, step-by-step replay controls, JSON payload inspector, tool call & retry telemetry, and persisted evaluation artifacts.*

### Evaluator Comparison
![Evaluator Comparison](docs/screenshots/evaluator-comparison.png)
*Side-by-side comparison columns for RuleBased, DeepEval, and RAGAS scores, statuses, spread, and per-metric explanations.*

### Hallucination Analytics
![Hallucination Analytics](docs/screenshots/hallucination-analytics.png)
*Dedicated Hallucination Analytics view breaking down findings by category, severity, agent version, dataset, and daily trend.*

### Benchmark Explorer
![Benchmark Explorer](docs/screenshots/benchmark-explorer.png)
*Versioned dataset catalog with JSON export, benchmark execution runner, pass/failure/skipped rates, average score, and hallucination rates.*

### Leaderboard
![Leaderboard](docs/screenshots/leaderboard.png)
*Ranked agent leaderboard paired with Agent Version Explorer showing `score_delta`, `accuracy_delta`, `hallucination_delta`, and release verdicts.*

### Human Review
![Human Review](docs/screenshots/human-review.png)
*Human Review workflow supporting `Correct`, `Incorrect`, and `Needs Review` verdicts, score overrides (`0.0 - 1.0`), override reasons, reviewer notes, and review queue filtering.*

---

## Documentation Index

- [System Architecture & Diagrams](docs/architecture.md)
- [Evaluation Workflow & Trace Lifecycle](docs/evaluation-workflow.md)
- [Database Schema & Mermaid ERD](docs/database-schema.md)
- [Dataset Versioning & Benchmark Guide](docs/datasets.md)
- [API Endpoint Reference & Examples](docs/api.md)
- [Deployment & Environment Guide](docs/deployment.md)
- [Testing & Coverage Report Guide](docs/testing.md)

---

## Final Acceptance Checklist

### Phase-by-Phase Verification
- [x] **Phase 1:** Environment inspection, modular architecture design, 14-table relational schema design
- [x] **Phase 2:** FastAPI setup, centralized settings, SQLAlchemy async ORM, Alembic migrations, `/health` & `/ready`
- [x] **Phase 3:** Agent Registry, version management, Run lifecycle enums, immutable chronological traces, tool calls, audit trail
- [x] **Phase 4:** `BaseEvaluator`, `EvaluatorRegistry`, `RuleBasedEvaluator` (8 metrics), retry/timeout `EvaluationEngine`, hallucination findings, artifacts
- [x] **Phase 5:** `AnalyticsService`, Leaderboard, `v1` vs `v2` deltas, configurable metric weights, Human Review overrides, observability metrics
- [x] **Phase 6:** `DeepEvalEvaluator` & `RagasEvaluator` (`mock` + `live` modes), dataset CRUD/upload/export/versioning, benchmark runner, evaluator comparison API
- [x] **Phase 7:** React + TypeScript + Tailwind + Recharts UI across all 6 pages (Overview, Runs, Visual Trace Explorer, Analytics/Hallucinations, Benchmarks, Leaderboard & Version Explorer)
- [x] **Phase 8:** Full-lifecycle backend integration tests + live Playwright browser E2E validation (`Agent -> Dataset -> Benchmark -> Evaluation -> Trace -> Leaderboard -> Human Review`)
- [x] **Phase 9:** Negative validation tests, secret redaction security tests, 10 & 50 concurrent benchmark runs, dataset integrity tests, 94% backend coverage report, `docs/testing.md`
- [x] **Phase 10:** Dockerfiles, Nginx config, `docker-compose.yml`, complete docs with Mermaid diagrams, README screenshot sections, checklist, and gap analysis

### Original Project 2 Success Criteria
- [x] **Agent runs are recorded** (`POST /api/v1/runs`, `POST /api/v1/runs/{id}/complete`)
- [x] **Traces are replayable** (chronological `AgentStep`s with `GET /api/v1/runs/{id}/trace` and UI step player)
- [x] **Tool calls are evaluated** (tool selection, argument match, execution availability, latency, timeouts, rate limits)
- [x] **Retries are evaluated** (retry frequency, retry recovery tracking, `retry_effectiveness`)
- [x] **DeepEval evaluations work** (5 metrics across offline deterministic mock & live SDK modes)
- [x] **RAGAS evaluations work** (4 metrics across offline deterministic mock & live SDK modes)
- [x] **Benchmark datasets run successfully** (versioned datasets + config snapshotting + item status counts)
- [x] **Hallucinations are classified** (5 structured categories + severities linked to evaluations)
- [x] **Human reviews work** (`Correct`, `Incorrect`, `Needs Review`, notes, override score)
- [x] **Agent versions are tracked** (`(agent_name, agent_version)` uniqueness & versioned runs)
- [x] **Leaderboards work** (weighted ranking + `v1` vs `v2` deltas)
- [x] **Evaluation history is preserved** (immutable traces, historical `evaluation_runs`, `analytics_snapshots`, `audit_logs`)
- [x] **Dashboards visualize results** (Overview, Runs, Trace Explorer, Evaluation/Hallucination Analytics, Benchmarks, Leaderboard)
- [x] **Automated tests pass** (`41` backend pytest tests at `94%` coverage, `4` Vitest component tests, `1` Playwright full-stack E2E test)
- [ ] **Docker Compose runtime smoke test on target container host** (`docker/backend.Dockerfile`, `docker/frontend.Dockerfile`, `docker/nginx.conf`, and `docker-compose.yml` are authored and verified syntactically; live `docker compose up` remains to be run on a host with Docker Engine installed)
- [x] **Documentation is complete** (`README.md`, `architecture.md`, `evaluation-workflow.md`, `database-schema.md`, `datasets.md`, `api.md`, `deployment.md`, `testing.md`)

---

## Final Gap Analysis

### Current Capabilities
- Complete 14-table relational persistence for runs, immutable traces, tool calls, multi-evaluator scores, categorized hallucinations, artifacts, datasets, benchmarks, human reviews, snapshots, and audit logs.
- Three pluggable evaluators (`RuleBased`, `DeepEval`, `RAGAS`) operating deterministically offline (`mock`) or via OpenAI-compatible judges (`live`) with retry backoff and timeouts.
- Full-stack UI with interactive timeline replay, artifact inspection, side-by-side evaluator comparison, dedicated hallucination analytics, benchmark pass/fail/skip metrics, version comparison deltas, and human review workflows.
- Automated verification spanning 41 backend tests (94% coverage), 4 frontend Vitest suites, `tsc -b` + Vite production build, and live Playwright browser validation.

### Current Limitations
- **Container Runtime Verification:** Docker Engine is not installed on the local Windows development machine, so `docker compose up --build` has not been executed live yet against PostgreSQL 16 (PostgreSQL config and SQLAlchemy/Alembic dialect support are wired, while automated tests ran against SQLite).
- **Benchmark Simulation vs External Live Agent Execution:** The benchmark runner evaluates dataset expectations using deterministic execution profiles (`accurate`, `degraded`) or caller-supplied `item_overrides` rather than dispatching live HTTP requests to external agent endpoints.
- **Single-Process Async Execution:** Evaluations currently execute inline within FastAPI request/benchmark lifecycles rather than an external background worker queue.
- **No Built-In Multi-Tenant Auth/RBAC:** Administrative actions record `actor` strings for auditing, without JWT/OAuth identity enforcement.

### Future Enhancements
- **Live Agent Endpoint Runner:** Add an HTTP/Webhook agent invocation adapter in `BenchmarkService` to execute live external agents directly during benchmark runs.
- **Async Distributed Worker Queue:** Offload high-volume DeepEval/RAGAS live judge batches to a Redis-backed Celery/ARQ worker pool.
- **PostgreSQL CI & Container Smoke Pipeline:** Add GitHub Actions CI running `docker compose up`, `alembic upgrade head` against PostgreSQL 16, `pytest`, `vitest`, and `playwright test`.
- **RBAC & SSO Authentication:** Add role-based permissions separating read-only viewers, benchmark operators, and human review approvers.
- *(Note: Dynamic LLM auto-routing across models/providers remains scoped strictly to Project 3 and is intentionally excluded from this repository.)*

---

## Project Structure

```text
agent-evaluation-platform/
├── backend/
│   ├── alembic/                  # 5 incremental schema migrations across 14 tables
│   ├── app/
│   │   ├── api/v1/               # Agents, runs, traces, evaluations, benchmarks, datasets, analytics, reviews
│   │   ├── core/                 # Config, JSON logging, recursive secret scrubbing
│   │   ├── evaluation/           # BaseEvaluator, Registry, Engine, RuleBased, DeepEval, RAGAS adapters
│   │   ├── models/               # SQLAlchemy async models (runs, steps, tool calls, hallucinations, snapshots)
│   │   └── services/             # Agent, RunTrace, Benchmark, Dataset, Analytics, Review, Audit
│   └── tests/                    # 41 pytest suites (unit, lifecycle, negative, security, concurrency)
├── frontend/                     # React + TypeScript + Vite + Recharts UI + Playwright E2E
├── docker/                       # Backend/Frontend Dockerfiles & Nginx proxy config
├── docs/                         # Architecture, Workflow, Schema ERD, Datasets, API, Deployment, Testing
├── docker-compose.yml            # Postgres 16 + FastAPI Backend + Nginx Frontend
├── LICENSE
└── README.md
```

---

## License

Distributed under the MIT License. See [`LICENSE`](LICENSE) for details.
