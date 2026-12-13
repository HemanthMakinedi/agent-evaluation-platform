# Benchmark Dataset Management & Versioning Guide

## Overview

Benchmark datasets provide deterministic ground-truth test cases for comparing agent versions (`v1` vs `v2` vs `v3`) across consistent expectations (`expected_intent`, `expected_tool`, `expected_arguments`, `expected_answer`, `expected_outcome`, and `reference_contexts`).

## Dataset Item Schema

```json
[
  {
    "task": "What is the weather in Hyderabad?",
    "expected_intent": "get_weather",
    "expected_tool": "weather_tool",
    "expected_arguments": {
      "city": "Hyderabad"
    },
    "expected_answer": "Hyderabad temperature is 29C and sunny.",
    "expected_outcome": "success",
    "reference_contexts": [
      "Hyderabad forecast report: 29C, sunny sky, light winds."
    ]
  }
]
```

> Both `reference_contexts` and the shorthand alias `contexts` are accepted during bulk JSON upload (`POST /api/v1/datasets/upload`).

## Immutable Versioning Lifecycle

1. **Create Dataset (`POST /api/v1/datasets`):** Registers a `(dataset_name, dataset_version)` tuple. Duplicate pairs return `409 Conflict`.
2. **Bulk Upload (`POST /api/v1/datasets/upload`):** Normalizes raw JSON `cases`. When `dataset_version` is omitted, the platform inspects existing versions for `dataset_name` and automatically bumps the semantic patch version (`1.0.0` &rarr; `1.0.1`), leaving prior versions completely untouched.
3. **Publish New Version (`PUT /api/v1/datasets/{dataset_id}`):** Supplying a new `dataset_version` creates a new immutable dataset version cloning items unless replacement items are supplied.
4. **Export Portable Bundle (`GET /api/v1/datasets/{dataset_id}/export`):** Exports the dataset version metadata and items in round-trip JSON format.

## Benchmark Runner Metrics

When executing `POST /api/v1/benchmarks/run`, the `BenchmarkService` snapshots the active `evaluation_config_version` and records:

- `agent_version`, `dataset_version`, `evaluation_config_version`
- `total_items`, `completed_items`, `passed_items`, `failed_items`, `skipped_items`
- `average_score` (weighted across enabled evaluators)
- `pass_rate` (`passed_items / completed_items * 100`)
- `hallucination_rate` (`items_with_hallucinations / completed_items * 100`)
- `tool_accuracy` (`exact_tool_matches / expected_tool_checks * 100`)
