import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import App from "../App";
import { apiClient } from "../api/client";

function mockDefaultApis() {
  vi.spyOn(apiClient, "getReadiness").mockResolvedValue({
    status: "ready",
    database: "connected",
    enabled_evaluators: ["rule_based", "deepeval", "ragas"],
  });

  vi.spyOn(apiClient, "getOverviewMetrics").mockResolvedValue({
    total_runs: 12,
    completed_runs: 10,
    failed_runs: 2,
    completion_rate_percent: 83.3,
    average_run_latency_ms: 145.2,
    evaluation_count: 204,
    successful_evaluations: 170,
    failed_evaluations: 28,
    error_evaluations: 6,
    evaluation_failures: 2,
    evaluation_timeouts: 0,
    average_score: 0.875,
    unweighted_average_score: 0.86,
    pass_rate_percent: 83.3,
    tool_accuracy_percent: 91.2,
    hallucination_rate_percent: 8.5,
    average_evaluation_duration_ms: 11.4,
    evaluator_latency: [
      {
        evaluator_type: "rule_based",
        evaluation_count: 96,
        avg_latency_ms: 1.2,
        max_latency_ms: 4.5,
        failures: 0,
        timeouts: 0,
      },
      {
        evaluator_type: "deepeval",
        evaluation_count: 60,
        avg_latency_ms: 4.8,
        max_latency_ms: 9.2,
        failures: 0,
        timeouts: 0,
      },
    ],
    evaluations_per_day: { "2026-12-13": 204 },
    evaluations_per_agent: { "support-agent:v2": 102 },
    evaluations_per_dataset: { "core-bench:1.0.0": 102 },
    automated_reviews: 204,
    human_reviews: {
      total: 4,
      correct: 2,
      incorrect: 1,
      needs_review: 1,
      overrides: 1,
      agreement_rate_percent: 66.7,
    },
    evaluation_trends: [
      {
        date: "2026-12-13",
        total_runs: 12,
        total_evaluations: 204,
        average_score: 0.875,
        pass_rate_percent: 83.3,
        hallucination_count: 2,
      },
    ],
  });

  const agentV1 = {
    id: 1,
    agent_id: "ag-v1",
    agent_name: "weather-agent",
    agent_version: "1.0.0",
    description: "Initial version",
    release_date: "2026-12-10T00:00:00Z",
    created_at: "2026-12-10T00:00:00Z",
    updated_at: "2026-12-10T00:00:00Z",
  };
  const agentV2 = {
    ...agentV1,
    id: 2,
    agent_id: "ag-v2",
    agent_version: "2.0.0",
    description: "Upgraded tool router",
  };

  vi.spyOn(apiClient, "listAgents").mockResolvedValue({
    items: [agentV2, agentV1],
    total: 2,
    page: 1,
    page_size: 100,
    total_pages: 1,
  });

  vi.spyOn(apiClient, "getLeaderboard").mockResolvedValue([
    {
      rank: 1,
      agent_id: "ag-v2",
      agent_name: "weather-agent",
      agent_version: "2.0.0",
      release_date: "2026-12-12T00:00:00Z",
      total_runs: 6,
      completed_runs: 6,
      total_evaluations: 102,
      average_score: 0.94,
      unweighted_average_score: 0.93,
      answer_accuracy_percent: 95.0,
      tool_selection_accuracy_percent: 100.0,
      hallucination_rate_percent: 0.0,
      completion_rate_percent: 100.0,
      avg_latency_ms: 88.0,
    },
    {
      rank: 2,
      agent_id: "ag-v1",
      agent_name: "weather-agent",
      agent_version: "1.0.0",
      release_date: "2026-12-10T00:00:00Z",
      total_runs: 6,
      completed_runs: 4,
      total_evaluations: 102,
      average_score: 0.72,
      unweighted_average_score: 0.7,
      answer_accuracy_percent: 71.0,
      tool_selection_accuracy_percent: 66.7,
      hallucination_rate_percent: 33.3,
      completion_rate_percent: 66.7,
      avg_latency_ms: 190.0,
    },
  ]);

  vi.spyOn(apiClient, "compareAgentVersions").mockResolvedValue({
    agent_name: "weather-agent",
    base: {
      rank: 2,
      agent_id: "ag-v1",
      agent_name: "weather-agent",
      agent_version: "1.0.0",
      release_date: "2026-12-10T00:00:00Z",
      total_runs: 6,
      completed_runs: 4,
      total_evaluations: 102,
      average_score: 0.72,
      unweighted_average_score: 0.7,
      answer_accuracy_percent: 71.0,
      tool_selection_accuracy_percent: 66.7,
      hallucination_rate_percent: 33.3,
      completion_rate_percent: 66.7,
      avg_latency_ms: 190.0,
    },
    target: {
      rank: 1,
      agent_id: "ag-v2",
      agent_name: "weather-agent",
      agent_version: "2.0.0",
      release_date: "2026-12-12T00:00:00Z",
      total_runs: 6,
      completed_runs: 6,
      total_evaluations: 102,
      average_score: 0.94,
      unweighted_average_score: 0.93,
      answer_accuracy_percent: 95.0,
      tool_selection_accuracy_percent: 100.0,
      hallucination_rate_percent: 0.0,
      completion_rate_percent: 100.0,
      avg_latency_ms: 88.0,
    },
    score_delta: 0.22,
    accuracy_delta: 24.0,
    tool_accuracy_delta: 33.3,
    hallucination_delta: -33.3,
    completion_rate_delta: 33.3,
    verdict: "improved",
  });

  vi.spyOn(apiClient, "listRuns").mockResolvedValue({
    items: [
      {
        id: 10,
        run_id: "run-abc-1234",
        agent: agentV2,
        task: "What is the weather in Hyderabad?",
        expected_tool: "weather_tool",
        actual_tool: "weather_tool",
        status: "completed",
        retry_count: 1,
        retry_succeeded: true,
        total_latency_ms: 112.5,
        started_at: "2026-12-13T00:00:00Z",
        completed_at: "2026-12-13T00:00:01Z",
        created_at: "2026-12-13T00:00:00Z",
        step_count: 3,
        tool_call_count: 1,
        average_score: 0.95,
      },
    ],
    total: 1,
    page: 1,
    page_size: 15,
    total_pages: 1,
  });

  vi.spyOn(apiClient, "getRunDetail").mockResolvedValue({
    id: 10,
    run_id: "run-abc-1234",
    agent: agentV2,
    task: "What is the weather in Hyderabad?",
    expected_intent: "get_weather",
    actual_intent: "get_weather",
    expected_tool: "weather_tool",
    actual_tool: "weather_tool",
    expected_arguments: { city: "Hyderabad" },
    actual_arguments: { city: "Hyderabad" },
    expected_answer: "29C and sunny.",
    actual_answer: "29C and sunny.",
    expected_outcome: "success",
    actual_outcome: "success",
    retrieved_contexts: ["Hyderabad weather report: 29C and sunny."],
    status: "completed",
    retry_count: 1,
    retry_succeeded: true,
    total_latency_ms: 112.5,
    is_trace_immutable: true,
    started_at: "2026-12-13T00:00:00Z",
    completed_at: "2026-12-13T00:00:01Z",
    created_at: "2026-12-13T00:00:00Z",
    steps: [],
    tool_calls: [],
    evaluations: [],
    hallucination_findings: [],
  });

  vi.spyOn(apiClient, "getRunTrace").mockResolvedValue({
    run_id: "run-abc-1234",
    agent_id: "ag-v2",
    agent_name: "weather-agent",
    agent_version: "2.0.0",
    task: "What is the weather in Hyderabad?",
    status: "completed",
    is_immutable: true,
    total_latency_ms: 112.5,
    retry_count: 1,
    steps: [
      {
        id: 1,
        step_id: "step-1",
        sequence_order: 1,
        step_type: "user_task",
        input_payload: { task: "What is the weather in Hyderabad?" },
        output_payload: null,
        latency_ms: 10,
        status: "success",
        timestamp: "2026-12-13T00:00:00Z",
        created_at: "2026-12-13T00:00:00Z",
      },
      {
        id: 2,
        step_id: "step-2",
        sequence_order: 2,
        step_type: "tool_call",
        input_payload: { tool: "weather_tool", city: "Hyderabad" },
        output_payload: { temp: "29C" },
        latency_ms: 72.5,
        status: "success",
        timestamp: "2026-12-13T00:00:01Z",
        created_at: "2026-12-13T00:00:01Z",
      },
      {
        id: 3,
        step_id: "step-3",
        sequence_order: 3,
        step_type: "final_answer",
        input_payload: null,
        output_payload: { answer: "29C and sunny." },
        latency_ms: 30,
        status: "success",
        timestamp: "2026-12-13T00:00:02Z",
        created_at: "2026-12-13T00:00:02Z",
      },
    ],
    tool_calls: [
      {
        id: 1,
        tool_call_id: "tc-1",
        step_id: 2,
        tool_name: "weather_tool",
        expected_tool_name: "weather_tool",
        arguments: { city: "Hyderabad" },
        expected_arguments: { city: "Hyderabad" },
        response_payload: { temp: "29C" },
        latency_ms: 72.5,
        status: "retry_recovered",
        error_message: null,
        attempt_number: 2,
        is_retry: true,
        created_at: "2026-12-13T00:00:01Z",
      },
    ],
    evaluations: [],
    hallucination_findings: [],
  });

  vi.spyOn(apiClient, "compareRunEvaluators").mockResolvedValue({
    run_id: "run-abc-1234",
    task: "What is the weather in Hyderabad?",
    agent_name: "weather-agent",
    agent_version: "2.0.0",
    score_spread: 0.04,
    evaluators: [
      {
        evaluator_type: "rule_based",
        average_score: 0.96,
        passed_count: 8,
        failed_count: 0,
        partial_count: 0,
        error_count: 0,
        hallucination_count: 0,
        artifact_count: 1,
        metrics: [
          {
            evaluation_id: "eval-rb-1",
            metric_name: "tool_selection",
            score: 1.0,
            status: "pass",
            match_classification: "Match",
            explanation: "Exact tool selected.",
            execution_time_ms: 0.4,
          },
        ],
      },
      {
        evaluator_type: "deepeval",
        average_score: 0.94,
        passed_count: 5,
        failed_count: 0,
        partial_count: 0,
        error_count: 0,
        hallucination_count: 0,
        artifact_count: 1,
        metrics: [
          {
            evaluation_id: "eval-de-1",
            metric_name: "deepeval_faithfulness",
            score: 0.94,
            status: "pass",
            match_classification: "Match",
            explanation: "[DeepEval:mock] Faithfulness=0.94.",
            execution_time_ms: 1.8,
          },
        ],
      },
      {
        evaluator_type: "ragas",
        average_score: 0.92,
        passed_count: 4,
        failed_count: 0,
        partial_count: 0,
        error_count: 0,
        hallucination_count: 0,
        artifact_count: 1,
        metrics: [
          {
            evaluation_id: "eval-rg-1",
            metric_name: "ragas_answer_correctness",
            score: 0.92,
            status: "pass",
            match_classification: "Match",
            explanation: "[RAGAS:mock] Answer Correctness=0.92.",
            execution_time_ms: 1.5,
          },
        ],
      },
    ],
  });

  vi.spyOn(apiClient, "createReview").mockResolvedValue({
    id: 1,
    review_id: "rev-1",
    evaluation_id_str: "eval-rb-1",
    run_id_str: "run-abc-1234",
    review_status: "Incorrect",
    reviewer: "alice",
    automated_score: 1.0,
    human_score: 0.5,
    override_reason: "Wrong region lookup",
    review_notes: "Manual audit override",
    reviewed_at: "2026-12-13T00:05:00Z",
    created_at: "2026-12-13T00:05:00Z",
  });

  vi.spyOn(apiClient, "getHallucinationMetrics").mockResolvedValue({
    total_findings: 5,
    runs_with_hallucinations: 2,
    total_runs: 12,
    hallucination_rate_percent: 16.7,
    by_category: { "Unsupported Claim": 3, "Factual Error": 2 },
    by_severity: { high: 2, medium: 3 },
    hallucinations_per_agent: { "weather-agent:1.0.0": 5 },
    hallucinations_per_dataset: { "core-bench:1.0.0": 5 },
    hallucination_trend: [
      { date: "2026-12-13", findings: 5, hallucination_rate_percent: 16.7 },
    ],
  });

  vi.spyOn(apiClient, "getToolMetrics").mockResolvedValue({
    total_tool_calls: 14,
    successful_tool_calls: 12,
    failed_tool_calls: 2,
    timeout_count: 1,
    rate_limit_count: 1,
    retry_recovered_count: 1,
    tool_availability_percent: 85.7,
    avg_tool_latency_ms: 48.2,
    tool_selection_accuracy_percent: 91.2,
    tool_argument_accuracy_percent: 89.5,
    total_retries: 2,
    retried_runs: 2,
    retry_success_rate_percent: 50.0,
    retry_effectiveness_score: 0.75,
    by_tool: [
      {
        tool_name: "weather_tool",
        total_calls: 14,
        successful_calls: 12,
        error_count: 2,
        success_rate_percent: 85.7,
        avg_latency_ms: 48.2,
      },
    ],
  });

  vi.spyOn(apiClient, "listReviews").mockResolvedValue({
    items: [],
    total: 0,
    page: 1,
    page_size: 50,
    total_pages: 0,
  });

  vi.spyOn(apiClient, "listEvaluationConfigs").mockResolvedValue([
    {
      id: 1,
      evaluator_type: "rule_based",
      is_enabled: true,
      pass_threshold: 0.75,
      partial_threshold: 0.45,
      timeout_seconds: 30,
      max_retries: 2,
      metric_weights: { tool_selection: 1.0 },
      config_payload: { mode: "deterministic" },
      created_at: "2026-12-13T00:00:00Z",
      updated_at: "2026-12-13T00:00:00Z",
    },
  ]);

  vi.spyOn(apiClient, "listDatasets").mockResolvedValue([
    {
      id: 1,
      dataset_id: "ds-1",
      dataset_name: "core-bench",
      dataset_version: "1.0.0",
      description: "Core benchmark suite",
      item_count: 4,
      created_at: "2026-12-12T00:00:00Z",
      updated_at: "2026-12-12T00:00:00Z",
    },
  ]);

  vi.spyOn(apiClient, "listBenchmarkRuns").mockResolvedValue([
    {
      id: 1,
      evaluation_run_id: "bench-run-1",
      dataset_id_str: "ds-1",
      dataset_name: "core-bench",
      dataset_version: "1.0.0",
      agent_id_str: "ag-v2",
      agent_name: "weather-agent",
      agent_version: "2.0.0",
      evaluation_config_version: "cfg-1234abcd",
      evaluation_config_snapshot: null,
      average_score: 0.91,
      pass_rate: 75.0,
      hallucination_rate: 0.0,
      tool_accuracy: 100.0,
      total_items: 4,
      completed_items: 3,
      passed_items: 3,
      failed_items: 0,
      skipped_items: 1,
      status: "completed",
      duration_ms: 420.0,
      started_at: "2026-12-13T00:00:00Z",
      completed_at: "2026-12-13T00:00:01Z",
    },
  ]);
}

describe("AgentEval Studio Frontend", () => {
  it("renders Overview Dashboard with live KPI metrics", async () => {
    mockDefaultApis();
    render(<App />);

    expect(await screen.findByText("Overview Dashboard")).toBeInTheDocument();
    expect((await screen.findAllByText("204")).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText("87.5%")).toBeInTheDocument();
    expect(screen.getByText("91.2%")).toBeInTheDocument();
  });

  it("supports side-by-side RuleBased/DeepEval/RAGAS comparison and Human Review workflow", async () => {
    mockDefaultApis();
    const user = userEvent.setup();
    render(<App />);

    await user.click(screen.getByRole("button", { name: /Agent Run Explorer/i }));
    expect(await screen.findByText("What is the weather in Hyderabad?")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Inspect" }));
    expect(
      await screen.findByText(/Side-by-Side Evaluator Comparison/i)
    ).toBeInTheDocument();
    expect(screen.getByTestId("evaluator-column-rule_based")).toBeInTheDocument();
    expect(screen.getByTestId("evaluator-column-deepeval")).toBeInTheDocument();
    expect(screen.getByTestId("evaluator-column-ragas")).toBeInTheDocument();

    // Open Human Review modal and submit Incorrect override
    const reviewButtons = screen.getAllByRole("button", { name: "Human Review" });
    await user.click(reviewButtons[0]);
    expect(await screen.findByText("Submit Human Review")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Incorrect" }));
    const scoreInput = screen.getByLabelText(/Override Score/i);
    await user.clear(scoreInput);
    await user.type(scoreInput, "0.5");
    await user.type(screen.getByLabelText(/Override Reason/i), "Wrong region lookup");
    await user.click(screen.getByRole("button", { name: "Submit Review" }));

    await waitFor(() => {
      expect(apiClient.createReview).toHaveBeenCalledTimes(1);
    });
  });

  it("replays visual Trace Explorer timeline steps interactively", async () => {
    mockDefaultApis();
    const user = userEvent.setup();
    render(<App />);

    await user.click(screen.getByRole("button", { name: /Trace Explorer/i }));
    expect(await screen.findByText("Execution Timeline & Latency Waterfall")).toBeInTheDocument();
    expect(screen.getByText("Step 1/3")).toBeInTheDocument();

    await user.click(screen.getByTitle("Next step"));
    expect(screen.getByText("Step 2/3")).toBeInTheDocument();
    expect(screen.getByText(/Step #2:/)).toBeInTheDocument();
  });

  it("displays Hallucination Analytics, Benchmark rates, and Agent Version Deltas", async () => {
    mockDefaultApis();
    const user = userEvent.setup();
    render(<App />);

    // Hallucination Analytics
    await user.click(screen.getByRole("button", { name: /Evaluation Analytics/i }));
    expect(await screen.findByText("Hallucinations by Category")).toBeInTheDocument();
    expect(screen.getByText("16.7%")).toBeInTheDocument();

    // Benchmark Explorer rates
    await user.click(screen.getByRole("button", { name: /Benchmark Explorer/i }));
    expect(await screen.findByText("Benchmark Explorer & Datasets")).toBeInTheDocument();
    expect(screen.getByText("75.0%")).toBeInTheDocument();
    expect(screen.getByText("25.0%")).toBeInTheDocument(); // 1/4 skipped rate
    expect(screen.getByText("91.0%")).toBeInTheDocument();

    // Agent Leaderboard & Version Comparison Deltas
    await user.click(screen.getByRole("button", { name: /Agent Leaderboard/i }));
    expect(
      await screen.findByText(/Agent Version Explorer/i)
    ).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Compare Versions" }));
    expect(await screen.findByText("+0.22")).toBeInTheDocument();
    expect(screen.getByText("+24.00%")).toBeInTheDocument();
    expect(screen.getByText("-33.30%")).toBeInTheDocument();
  });
});
