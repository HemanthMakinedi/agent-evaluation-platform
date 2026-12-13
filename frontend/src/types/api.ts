export type RunStatus = "created" | "running" | "completed" | "failed" | "cancelled";

export type StepType =
  | "user_task"
  | "reasoning"
  | "tool_selection"
  | "tool_call"
  | "tool_response"
  | "retry"
  | "error"
  | "final_answer"
  | "evaluation";

export type ToolCallStatus =
  | "success"
  | "failure"
  | "timeout"
  | "rate_limit"
  | "retry_recovered"
  | "error";

export type EvaluationStatus = "pass" | "partial" | "fail" | "error";

export type MatchClassification = "Match" | "Partial Match" | "Mismatch";

export type HallucinationCategory =
  | "Factual Error"
  | "Unsupported Claim"
  | "Tool Misuse"
  | "Missing Information"
  | "Reasoning Failure";

export type HallucinationSeverity = "low" | "medium" | "high" | "critical";

export type ReviewStatus = "Correct" | "Incorrect" | "Needs Review";

export interface HealthResponse {
  status: string;
  service?: string;
  version?: string;
}

export interface ReadinessResponse {
  status: string;
  database: string;
  enabled_evaluators?: string[];
}

export interface AgentItem {
  id: number;
  agent_id: string;
  agent_name: string;
  agent_version: string;
  description: string | null;
  release_date: string;
  created_at: string;
  updated_at: string;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface HallucinationFindingItem {
  id: number;
  finding_id: string;
  category: HallucinationCategory;
  severity: HallucinationSeverity;
  explanation: string;
  created_at: string;
}

export interface EvaluationArtifactItem {
  id: number;
  artifact_id: string;
  evaluator_type: string;
  artifact_type: string;
  raw_output: Record<string, unknown> | null;
  evaluator_metadata: Record<string, unknown> | null;
  debug_info: Record<string, unknown> | null;
  created_at: string;
}

export interface EvaluationItem {
  id: number;
  evaluation_id: string;
  run_id_str: string | null;
  evaluator_type: string;
  metric_name: string;
  score: number | null;
  confidence_score: number;
  status: EvaluationStatus;
  match_classification: MatchClassification | null;
  expected_value: unknown;
  actual_value: unknown;
  explanation: string;
  extra_metadata: Record<string, unknown> | null;
  execution_time_ms: number;
  created_at: string;
  hallucination_findings: HallucinationFindingItem[];
  artifacts: EvaluationArtifactItem[];
}

export interface AgentStepItem {
  id: number;
  step_id: string;
  sequence_order: number;
  step_type: StepType;
  input_payload: Record<string, unknown> | null;
  output_payload: Record<string, unknown> | null;
  latency_ms: number;
  status: string;
  timestamp: string;
  created_at: string;
}

export interface ToolCallItem {
  id: number;
  tool_call_id: string;
  step_id: number | null;
  tool_name: string;
  expected_tool_name: string | null;
  arguments: Record<string, unknown> | null;
  expected_arguments: Record<string, unknown> | null;
  response_payload: Record<string, unknown> | null;
  latency_ms: number;
  status: ToolCallStatus;
  error_message: string | null;
  attempt_number: number;
  is_retry: boolean;
  created_at: string;
}

export interface AgentRunSummary {
  id: number;
  run_id: string;
  agent: AgentItem;
  task: string;
  expected_tool: string | null;
  actual_tool: string | null;
  status: RunStatus;
  retry_count: number;
  retry_succeeded: boolean | null;
  total_latency_ms: number;
  started_at: string;
  completed_at: string | null;
  created_at: string;
  step_count: number;
  tool_call_count: number;
  average_score: number | null;
}

export interface AgentRunDetail {
  id: number;
  run_id: string;
  agent: AgentItem;
  task: string;
  expected_intent: string | null;
  actual_intent: string | null;
  expected_tool: string | null;
  actual_tool: string | null;
  expected_arguments: Record<string, unknown> | null;
  actual_arguments: Record<string, unknown> | null;
  expected_answer: string | null;
  actual_answer: string | null;
  expected_outcome: string | null;
  actual_outcome: string | null;
  retrieved_contexts: string[] | null;
  status: RunStatus;
  retry_count: number;
  retry_succeeded: boolean | null;
  total_latency_ms: number;
  is_trace_immutable: boolean;
  started_at: string;
  completed_at: string | null;
  created_at: string;
  steps: AgentStepItem[];
  tool_calls: ToolCallItem[];
  evaluations: EvaluationItem[];
  hallucination_findings: HallucinationFindingItem[];
}

export interface ReplayableTraceResponse {
  run_id: string;
  agent_id: string;
  agent_name: string;
  agent_version: string;
  task: string;
  status: RunStatus;
  is_immutable: boolean;
  total_latency_ms: number;
  retry_count: number;
  steps: AgentStepItem[];
  tool_calls: ToolCallItem[];
  evaluations: EvaluationItem[];
  hallucination_findings: HallucinationFindingItem[];
}

export interface EvaluatorComparisonMetric {
  evaluation_id: string;
  metric_name: string;
  score: number | null;
  status: string;
  match_classification: string | null;
  explanation: string;
  execution_time_ms: number;
}

export interface EvaluatorComparisonGroup {
  evaluator_type: string;
  average_score: number | null;
  passed_count: number;
  failed_count: number;
  partial_count: number;
  error_count: number;
  hallucination_count: number;
  artifact_count: number;
  metrics: EvaluatorComparisonMetric[];
}

export interface RunEvaluatorComparisonResponse {
  run_id: string;
  task: string;
  agent_name: string | null;
  agent_version: string | null;
  evaluators: EvaluatorComparisonGroup[];
  score_spread: number | null;
}

export interface EvaluatorLatencyItem {
  evaluator_type: string;
  evaluation_count: number;
  avg_latency_ms: number;
  max_latency_ms: number;
  failures: number;
  timeouts: number;
}

export interface HumanReviewSummaryMetrics {
  total: number;
  correct: number;
  incorrect: number;
  needs_review: number;
  overrides: number;
  agreement_rate_percent: number | null;
}

export interface EvaluationTrendItem {
  date: string;
  total_runs: number;
  total_evaluations: number;
  average_score: number | null;
  pass_rate_percent: number;
  hallucination_count: number;
}

export interface OverviewMetricsResponse {
  total_runs: number;
  completed_runs: number;
  failed_runs: number;
  completion_rate_percent: number;
  average_run_latency_ms: number;
  evaluation_count: number;
  successful_evaluations: number;
  failed_evaluations: number;
  error_evaluations: number;
  evaluation_failures: number;
  evaluation_timeouts: number;
  average_score: number | null;
  unweighted_average_score: number | null;
  pass_rate_percent: number;
  tool_accuracy_percent: number;
  hallucination_rate_percent: number;
  average_evaluation_duration_ms: number;
  evaluator_latency: EvaluatorLatencyItem[];
  evaluations_per_day: Record<string, number>;
  evaluations_per_agent: Record<string, number>;
  evaluations_per_dataset: Record<string, number>;
  automated_reviews: number;
  human_reviews: HumanReviewSummaryMetrics;
  evaluation_trends: EvaluationTrendItem[];
}

export interface ToolBreakdownItem {
  tool_name: string;
  total_calls: number;
  successful_calls: number;
  error_count: number;
  success_rate_percent: number;
  avg_latency_ms: number;
}

export interface ToolMetricsResponse {
  total_tool_calls: number;
  successful_tool_calls: number;
  failed_tool_calls: number;
  timeout_count: number;
  rate_limit_count: number;
  retry_recovered_count: number;
  tool_availability_percent: number | null;
  avg_tool_latency_ms: number;
  tool_selection_accuracy_percent: number;
  tool_argument_accuracy_percent: number;
  total_retries: number;
  retried_runs: number;
  retry_success_rate_percent: number | null;
  retry_effectiveness_score: number | null;
  by_tool: ToolBreakdownItem[];
}

export interface HallucinationTrendItem {
  date: string;
  findings: number;
  hallucination_rate_percent: number;
}

export interface HallucinationMetricsResponse {
  total_findings: number;
  runs_with_hallucinations: number;
  total_runs: number;
  hallucination_rate_percent: number;
  by_category: Record<string, number>;
  by_severity: Record<string, number>;
  hallucinations_per_agent: Record<string, number>;
  hallucinations_per_dataset: Record<string, number>;
  hallucination_trend: HallucinationTrendItem[];
}

export interface LeaderboardEntry {
  rank: number;
  agent_id: string;
  agent_name: string;
  agent_version: string;
  release_date: string;
  total_runs: number;
  completed_runs: number;
  total_evaluations: number;
  average_score: number;
  unweighted_average_score: number;
  answer_accuracy_percent: number;
  tool_selection_accuracy_percent: number;
  hallucination_rate_percent: number;
  completion_rate_percent: number;
  avg_latency_ms: number;
}

export interface AgentVersionComparisonResponse {
  agent_name: string;
  base: LeaderboardEntry;
  target: LeaderboardEntry;
  score_delta: number;
  accuracy_delta: number;
  tool_accuracy_delta: number;
  hallucination_delta: number;
  completion_rate_delta: number;
  verdict: "improved" | "regressed" | "unchanged";
}

export interface EvaluationConfigItem {
  id: number;
  evaluator_type: string;
  is_enabled: boolean;
  pass_threshold: number;
  partial_threshold: number;
  timeout_seconds: number;
  max_retries: number;
  metric_weights: Record<string, number> | null;
  config_payload: Record<string, unknown> | null;
  created_at: string;
  updated_at: string;
}

export interface HumanReviewItem {
  id: number;
  review_id: string;
  evaluation_id_str: string;
  run_id_str: string;
  review_status: ReviewStatus;
  reviewer: string;
  automated_score: number | null;
  human_score: number | null;
  override_reason: string | null;
  review_notes: string | null;
  reviewed_at: string;
  created_at: string;
}

export interface DatasetItem {
  id: number;
  item_id: string;
  task: string;
  expected_intent: string | null;
  expected_tool: string | null;
  expected_arguments: Record<string, unknown> | null;
  expected_answer: string | null;
  expected_outcome: string | null;
  reference_contexts: string[] | null;
  created_at: string;
}

export interface DatasetSummary {
  id: number;
  dataset_id: string;
  dataset_name: string;
  dataset_version: string;
  description: string | null;
  item_count: number;
  created_at: string;
  updated_at: string;
}

export interface DatasetDetail extends DatasetSummary {
  items: DatasetItem[];
}

export interface BenchmarkRunItem {
  id: number;
  evaluation_run_id: string;
  dataset_id_str: string;
  dataset_name: string;
  dataset_version: string;
  agent_id_str: string;
  agent_name: string;
  agent_version: string;
  evaluation_config_version: string;
  evaluation_config_snapshot: Record<string, unknown> | null;
  average_score: number | null;
  pass_rate: number | null;
  hallucination_rate: number | null;
  tool_accuracy: number | null;
  total_items: number;
  completed_items: number;
  passed_items: number;
  failed_items: number;
  skipped_items: number;
  status: RunStatus;
  duration_ms: number | null;
  started_at: string;
  completed_at: string | null;
}

export interface CreateAgentPayload {
  agent_name: string;
  agent_version: string;
  description?: string;
}

export interface CreateReviewPayload {
  evaluation_id: string;
  review_status: ReviewStatus;
  reviewer: string;
  human_score?: number | null;
  override_reason?: string | null;
  review_notes?: string | null;
}

export interface CreateRunPayload {
  agent_id: string;
  task: string;
  expected_intent?: string;
  actual_intent?: string;
  expected_tool?: string;
  actual_tool?: string;
  expected_arguments?: Record<string, unknown>;
  actual_arguments?: Record<string, unknown>;
  expected_answer?: string;
  actual_answer?: string;
  expected_outcome?: string;
  actual_outcome?: string;
  retrieved_contexts?: string[];
  status: RunStatus;
  steps?: Array<{
    step_type: StepType;
    sequence_order: number;
    input_payload?: Record<string, unknown>;
    output_payload?: Record<string, unknown>;
    latency_ms: number;
    status: string;
  }>;
  tool_calls?: Array<{
    tool_name: string;
    expected_tool_name?: string;
    status: ToolCallStatus;
    arguments?: Record<string, unknown>;
    expected_arguments?: Record<string, unknown>;
    response_payload?: Record<string, unknown>;
    latency_ms: number;
    attempt_number?: number;
    is_retry?: boolean;
    step_sequence_order?: number;
  }>;
}

export interface RunBenchmarkPayload {
  dataset_id: string;
  agent_id: string;
  simulation_profile?: string;
  evaluator_types?: string[];
}

export interface CreateDatasetPayload {
  dataset_name: string;
  dataset_version: string;
  description?: string;
  items: Array<{
    task: string;
    expected_intent?: string;
    expected_tool?: string;
    expected_arguments?: Record<string, unknown>;
    expected_answer?: string;
    reference_contexts?: string[];
  }>;
}
