# Database Schema & Entity-Relationship Diagram

## Normalized Tables (14 Models)

1. `agents` — Versioned AI agent registry (`agent_id`, `agent_name`, `agent_version`, `description`, `release_date`) with unique constraint on `(agent_name, agent_version)`.
2. `agent_runs` — Agent execution records storing task, expected vs actual intent/tool/arguments/answer/outcome, `retrieved_contexts`, `status` enum, `retry_count`, `retry_succeeded`, `total_latency_ms`, and optional `dataset_item_id`.
3. `agent_steps` — Replayable chronological execution spans (`sequence_order`, `step_type` enum, `input_payload`, `output_payload`, `latency_ms`, `status`, `timestamp`).
4. `tool_calls` — Granular tool execution telemetry (`tool_name`, `expected_tool_name`, `arguments`, `expected_arguments`, `response_payload`, `latency_ms`, `status`, `error_message`, `attempt_number`, `is_retry`).
5. `evaluations` — Normalized evaluator metric rows (`evaluator_type`, `metric_name`, `score`, `confidence_score`, `status`, `match_classification`, `expected_value`, `actual_value`, `explanation`, `execution_time_ms`).
6. `hallucination_findings` — Categorized hallucination findings linked to runs and evaluations (`category`: `Factual Error`, `Unsupported Claim`, `Tool Misuse`, `Missing Information`, `Reasoning Failure`; `severity`: `low`–`critical`).
7. `benchmark_datasets` — Versioned benchmark dataset catalog (`dataset_id`, `dataset_name`, `dataset_version`, `description`).
8. `benchmark_dataset_items` — Individual benchmark tasks and ground-truth expectations (`task`, `expected_intent`, `expected_tool`, `expected_arguments`, `expected_answer`, `expected_outcome`, `reference_contexts`).
9. `evaluation_runs` — Historical benchmark executions tracking `agent_version`, `dataset_version`, `evaluation_config_version`, `evaluation_config_snapshot`, `total_items`, `completed_items`, `passed_items`, `failed_items`, `skipped_items`, `average_score`, `pass_rate`, `hallucination_rate`, `tool_accuracy`, and `duration_ms`.
10. `human_reviews` — Reviewer verification verdicts (`review_status`: `Correct` / `Incorrect` / `Needs Review`, `reviewer`, `automated_score`, `human_score`, `override_reason`, `review_notes`, `reviewed_at`).
11. `evaluation_configs` — Runtime evaluator thresholds, enable/disable flags, retry/timeout settings, and `metric_weights`.
12. `evaluation_artifacts` — Raw evaluator outputs (`raw_output`), `evaluator_metadata`, and `debug_info` JSON payloads.
13. `analytics_snapshots` — Persisted point-in-time analytics snapshots (`snapshot_type`: `leaderboard`, `agent`, `dataset`; `scope_key`, `payload`, `computed_at`).
14. `audit_logs` — Immutable administrative audit trail (`entity_type`, `entity_id`, `change_type`, `actor`, `previous_value`, `new_value`).

## Entity-Relationship Diagram

```mermaid
erDiagram
    agents ||--o{ agent_runs : "executes"
    agents ||--o{ evaluation_runs : "benchmarked_in"
    benchmark_datasets ||--o{ benchmark_dataset_items : "contains"
    benchmark_datasets ||--o{ evaluation_runs : "evaluates"
    benchmark_dataset_items ||--o{ agent_runs : "spawns"
    evaluation_runs ||--o{ evaluations : "aggregates"
    agent_runs ||--o{ agent_steps : "traces"
    agent_runs ||--o{ tool_calls : "invokes"
    agent_runs ||--o{ evaluations : "scored_by"
    agent_runs ||--o{ hallucination_findings : "flagged_with"
    agent_runs ||--o{ human_reviews : "reviewed_on"
    agent_runs ||--o{ evaluation_artifacts : "stores_artifacts"
    agent_steps ||--o{ tool_calls : "links"
    evaluations ||--o{ hallucination_findings : "records"
    evaluations ||--o{ human_reviews : "reviewed_by"
    evaluations ||--o{ evaluation_artifacts : "produces"

    agents {
        int id PK
        string agent_id UK
        string agent_name
        string agent_version
        datetime release_date
    }

    agent_runs {
        int id PK
        string run_id UK
        int agent_id FK
        int dataset_item_id FK
        string status
        int retry_count
        float total_latency_ms
    }

    evaluation_runs {
        int id PK
        string evaluation_run_id UK
        int dataset_id FK
        int agent_id FK
        string agent_version
        string dataset_version
        string evaluation_config_version
        float average_score
        float pass_rate
        float hallucination_rate
        int total_items
        int passed_items
        int failed_items
        int skipped_items
        string status
    }

    evaluation_configs {
        int id PK
        string evaluator_type UK
        bool is_enabled
        float pass_threshold
        float partial_threshold
        float timeout_seconds
        int max_retries
        json metric_weights
        json config_payload
    }

    evaluation_artifacts {
        int id PK
        string artifact_id UK
        int run_id FK
        int evaluation_id FK
        string evaluator_type
        string artifact_type
        json raw_output
        json evaluator_metadata
        json debug_info
    }

    analytics_snapshots {
        int id PK
        string snapshot_id UK
        string snapshot_type
        string scope_key
        json payload
        datetime computed_at
    }
```
