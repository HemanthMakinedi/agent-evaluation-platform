# API Reference

All domain endpoints are mounted under `/api/v1`. Health and readiness endpoints are mounted at `/health` and `/ready`.

Interactive OpenAPI documentation is available at `/docs` when running the FastAPI server.

## Endpoint Summary

| Group | Method & Path | Purpose |
| :--- | :--- | :--- |
| **Health** | `GET /health` | Liveness probe confirming FastAPI availability |
| **Health** | `GET /ready` | Readiness probe validating DB connectivity and enabled evaluators (`503` if degraded) |
| **Agents** | `POST /api/v1/agents` | Register an agent version (`agent_name`, `agent_version`, `description`) |
| **Agents** | `GET /api/v1/agents` | List/filter registered agents with pagination |
| **Agents** | `GET /api/v1/agents/{agent_id}` | Fetch single registered agent version |
| **Runs & Traces** | `POST /api/v1/runs` | Record an agent run (+ steps & tool calls); auto-evaluates terminal runs |
| **Runs & Traces** | `GET /api/v1/runs` | Search, filter (`agent_name`, `agent_version`, `status`, date range), and paginate runs |
| **Runs & Traces** | `GET /api/v1/runs/{run_id}` | Retrieve full run detail (`steps`, `tool_calls`, `evaluations`, `hallucination_findings`) |
| **Runs & Traces** | `GET /api/v1/runs/{run_id}/trace` | Retrieve chronological replayable trace timeline with artifacts |
| **Runs & Traces** | `POST /api/v1/runs/{run_id}/steps` | Append trace step to non-terminal run (`409` if finalized) |
| **Runs & Traces** | `POST /api/v1/runs/{run_id}/tool-calls` | Record tool call on non-terminal run |
| **Runs & Traces** | `POST /api/v1/runs/{run_id}/complete` | Finalize run into terminal immutable state and trigger evaluations |
| **Evaluations** | `GET /api/v1/evaluations` | Filter & paginate evaluation metric results |
| **Evaluations** | `GET /api/v1/evaluations/compare/{run_id}` | Side-by-side comparison of `rule_based`, `deepeval`, and `ragas` for one run |
| **Evaluations** | `POST /api/v1/evaluations/run/{run_id}` | Trigger evaluation on an existing run |
| **Evaluations** | `GET /api/v1/evaluations/configs` | List evaluator configs, thresholds, and metric weights |
| **Evaluations** | `PUT /api/v1/evaluations/configs/{evaluator_type}` | Update thresholds/flags/weights (writes `AuditLog`) |
| **Reviews** | `POST /api/v1/reviews` | Submit Human Review (`Correct`, `Incorrect`, `Needs Review`, `human_score`, `override_reason`, `review_notes`) |
| **Reviews** | `GET /api/v1/reviews` | Filter & paginate human review records |
| **Analytics** | `GET /api/v1/leaderboard` | Ranked agent versions by weighted evaluation score |
| **Analytics** | `GET /api/v1/leaderboard/compare` | Compare `base_version` vs `target_version` (`score_delta`, `accuracy_delta`, `hallucination_delta`) |
| **Analytics** | `GET /api/v1/metrics/overview` | Overview KPIs, evaluator latency, automated vs human reviews, and daily trends |
| **Analytics** | `GET /api/v1/metrics/tools` | Tool selection accuracy, argument accuracy, availability, latency, and retry recovery |
| **Analytics** | `GET /api/v1/metrics/hallucinations` | Hallucination rate, category/severity counts, and agent/dataset trends |
| **Analytics** | `POST /api/v1/metrics/snapshots` | Compute and persist a point-in-time analytics snapshot |
| **Datasets** | `POST /api/v1/datasets` | Create a versioned benchmark dataset |
| **Datasets** | `POST /api/v1/datasets/upload` | Bulk upload JSON cases (auto-increments patch version when omitted) |
| **Datasets** | `GET /api/v1/datasets` | List datasets and versions |
| **Datasets** | `GET /api/v1/datasets/{dataset_id}` | Fetch dataset details and items |
| **Datasets** | `PUT /api/v1/datasets/{dataset_id}` | Update dataset or publish a new immutable version |
| **Datasets** | `GET /api/v1/datasets/{dataset_id}/export` | Export portable dataset JSON bundle |
| **Benchmarks** | `POST /api/v1/benchmarks/run` | Execute benchmark run for dataset + agent version |
| **Benchmarks** | `GET /api/v1/benchmarks/runs` | List historical benchmark runs |
| **Benchmarks** | `GET /api/v1/benchmarks/runs/{evaluation_run_id}` | Fetch single benchmark run metrics & config snapshot |
| **Audit** | `GET /api/v1/audit` | Query immutable administrative audit trail |

## Example Requests

### 1. Register an Agent Version
```json
POST /api/v1/agents
{
  "agent_name": "weather-agent",
  "agent_version": "2.0.0",
  "description": "Improved tool routing and grounding"
}
```

### 2. Submit a Completed Agent Run with Replayable Trace
```json
POST /api/v1/runs
{
  "agent_id": "<agent_id>",
  "task": "What is the weather in Hyderabad?",
  "expected_intent": "get_weather",
  "actual_intent": "get_weather",
  "expected_tool": "weather_tool",
  "actual_tool": "weather_tool",
  "expected_arguments": {"city": "Hyderabad"},
  "actual_arguments": {"city": "Hyderabad"},
  "expected_answer": "Hyderabad is 29C and sunny.",
  "actual_answer": "Hyderabad is 29C and sunny.",
  "retrieved_contexts": ["Hyderabad weather forecast: 29C, sunny sky."],
  "status": "completed",
  "steps": [
    {"step_type": "user_task", "sequence_order": 1, "latency_ms": 5},
    {"step_type": "tool_call", "sequence_order": 2, "latency_ms": 40},
    {"step_type": "final_answer", "sequence_order": 3, "latency_ms": 15}
  ]
}
```

### 3. Submit a Human Review Score Override
```json
POST /api/v1/reviews
{
  "evaluation_id": "<evaluation_id>",
  "review_status": "Incorrect",
  "reviewer": "qa_lead",
  "human_score": 0.45,
  "override_reason": "Omitted forecast humidity requirement",
  "review_notes": "Flagged during release audit."
}
```
