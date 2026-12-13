# Evaluation Workflow & Execution Trace Lifecycle

## End-to-End Evaluation Workflow

Every agent execution run or benchmark item flows through a unified lifecycle that captures chronological trace spans, tool invocations, retry recovery, automated multi-evaluator scoring, hallucination detection, artifact persistence, and optional human review overrides.

```mermaid
sequenceDiagram
    autonumber
    participant User as Client / BenchmarkService
    participant API as FastAPI API Layer
    participant Trace as RunTraceService
    participant Engine as EvaluationEngine
    participant RB as RuleBasedEvaluator
    participant DE as DeepEvalEvaluator
    participant RG as RagasEvaluator
    participant DB as SQLite / PostgreSQL
    participant HR as Human Reviewer

    User->>API: POST /api/v1/runs (or /benchmarks/run)
    API->>Trace: Create AgentRun + AgentSteps + ToolCalls (scrub secrets)
    Trace->>DB: Persist trace (immutable once terminal)
    API->>Engine: evaluate_run(run)
    Engine->>DB: Load enabled EvaluationConfigs & weights
    par RuleBased (8 metrics)
        Engine->>RB: evaluate(EvaluationContext)
        RB-->>Engine: intent, tool, args, exec, retry, accuracy, relevance, completeness
    and DeepEval (5 metrics)
        Engine->>DE: evaluate(EvaluationContext) [mock or live]
        DE-->>Engine: relevancy, faithfulness, hallucination, precision, recall
    and RAGAS (4 metrics)
        Engine->>RG: evaluate(EvaluationContext) [mock or live]
        RG-->>Engine: faithfulness, context_relevance, answer_correctness, context_precision
    end
    Engine->>DB: Persist Evaluations + linked HallucinationFindings + EvaluationArtifacts
    API-->>User: Return RunDetail + 17 Evaluations + Artifacts

    User->>API: GET /api/v1/evaluations/compare/{run_id}
    API-->>User: Grouped RuleBased vs DeepEval vs RAGAS comparison + score_spread

    HR->>API: POST /api/v1/reviews (Correct / Incorrect / Needs Review + override score)
    API->>DB: Store HumanReview & update overview agreement telemetry
```

## Controlled Trace Step State Flow

Each execution trace records ordered spans using the controlled `StepType` enum:

```mermaid
flowchart LR
    UT["user_task"] --> RS["reasoning"]
    RS --> TS["tool_selection"]
    TS --> TC["tool_call"]
    TC --> TR["tool_response"]
    TR -->|timeout / rate_limit / error| RT["retry"]
    RT --> TC
    TR -->|terminal failure| ER["error"]
    TR -->|success| FA["final_answer"]
    ER --> FA
    FA --> EV["evaluation"]
```

## Normalized `EvaluationResult` & Threshold Mapping

Every evaluator returns normalized `EvaluationResult` objects evaluated against runtime `EvaluationConfig` thresholds:

- **Pass / Match:** `score >= pass_threshold` (default `0.75`)
- **Partial / Partial Match:** `partial_threshold <= score < pass_threshold` (default `0.45 <= score < 0.75`)
- **Fail / Mismatch:** `score < partial_threshold`
- **Error:** Evaluator raised an unhandled exception or exceeded `timeout_seconds` after `max_retries` exponential backoff attempts; emits an `error_debug` `EvaluationArtifact` with credentials scrubbed.
