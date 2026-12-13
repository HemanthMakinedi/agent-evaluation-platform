# System Architecture

## Overview

The **Agent Evaluation Platform** is a modular, full-stack system for evaluating the entire AI agent execution lifecycle—covering intent understanding, tool selection, argument accuracy, tool reliability, retry recovery, hallucination classification, final answer quality, replayable execution traces, versioned benchmarks, and human verification overrides.

## Layered Architecture

```mermaid
flowchart TD
    UI["React + TypeScript + Vite + Tailwind + Recharts Frontend"]
    NG["Nginx Reverse Proxy / Vite Dev Proxy"]
    API["FastAPI API Layer (/api/v1, /health, /ready)"]

    subgraph Services["Modular Domain Services"]
        AR["AgentRegistryService"]
        RT["RunTraceService"]
        DS["DatasetService"]
        BS["BenchmarkService"]
        HR["HumanReviewService"]
        AN["AnalyticsService"]
        AU["AuditService"]
    end

    subgraph Engine["Pluggable Evaluation Engine"]
        ORC["EvaluationEngine (Retries, Timeout, Backoff)"]
        REG["EvaluatorRegistry"]
        RB["RuleBasedEvaluator (8 Metrics)"]
        DE["DeepEvalEvaluator (5 Metrics · mock / live)"]
        RG["RagasEvaluator (4 Metrics · mock / live)"]
    end

    SEC["Security & Redaction Layer (sanitize_mapping / scrub_secrets)"]
    DB[("SQLite (Dev/Test) / PostgreSQL 16 (Prod)")]

    UI -->|HTTP/JSON| NG
    NG -->|/api, /health, /ready| API
    API --> AR
    API --> RT
    API --> DS
    API --> BS
    API --> HR
    API --> AN
    API --> AU
    BS --> DS
    BS --> RT
    BS --> ORC
    RT --> ORC
    ORC --> REG
    REG --> RB
    REG --> DE
    REG --> RG
    Services --> SEC
    ORC --> SEC
    SEC --> DB
```

## Core Component Responsibilities

| Component | Module | Responsibility |
| :--- | :--- | :--- |
| **API Layer** | `backend/app/api/v1/` | Request validation (Pydantic v2), HTTP error mapping (`400`/`404`/`409`/`422`/`503`), clean dependency injection |
| **Agent Registry** | `backend/app/services/agent_service.py` | Registers immutable `(agent_name, agent_version)` releases and logs `AuditLog` entries |
| **Run & Trace Service** | `backend/app/services/run_trace_service.py` | Tracks run state transitions (`created` &rarr; `running` &rarr; terminal), records ordered trace steps & tool calls, enforces trace immutability |
| **Evaluation Engine** | `backend/app/evaluation/engine.py` | Orchestrates enabled evaluators (`RuleBasedEvaluator`, `DeepEvalEvaluator`, `RagasEvaluator`), applies exponential backoff & asyncio timeouts, generates `EvaluationResult`, links `HallucinationFinding`s, and stores `EvaluationArtifact`s |
| **Dataset & Benchmark Services** | `backend/app/services/dataset_service.py`, `benchmark_service.py` | Manages versioned datasets, import/export, config snapshotting (`evaluation_config_version`), benchmark execution, and cross-evaluator run comparison |
| **Analytics & Leaderboard** | `backend/app/services/analytics_service.py` | Computes weighted averages, agent leaderboards, `v1` vs `v2` deltas, hallucination breakdowns, tool/retry reliability, and persisted `AnalyticsSnapshot`s |
| **Human Review Service** | `backend/app/services/review_service.py` | Records `Correct`, `Incorrect`, `Needs Review` verdicts, reviewer notes, and `human_score` overrides |
| **Security & Auditing** | `backend/app/core/security.py`, `audit_service.py` | Masks sensitive keys (`api_key`, `authorization`, `password`, `secret`) and patterns (`sk-...`, `Bearer ...`) before persisting traces, logs, audits, or artifacts |
| **Frontend Dashboard** | `frontend/src/` | Interactive Overview Dashboard, Agent Run Explorer, Visual Trace Timeline Replay, Evaluation & Hallucination Analytics, Benchmark Explorer, and Agent Leaderboard / Version Explorer |

## Architectural Guardrails

1. **Trace Immutability:** Once an `AgentRun` reaches `completed`, `failed`, or `cancelled`, SQLAlchemy `before_update` and `before_delete` hooks block mutation of `agent_steps`, `tool_calls`, finalized `agent_runs`, and `audit_logs`.
2. **Offline-First Reproducibility:** Both `DeepEvalEvaluator` and `RagasEvaluator` default to `EVALUATOR_MODE=mock` for zero-cost, offline, deterministic scoring while keeping `EVALUATOR_MODE=live` ready via environment-supplied judge credentials.
3. **Zero Credential Persistence:** Every incoming payload, error trace, and evaluator artifact passes through recursive dictionary/list scrubbing before storage or serialization.
