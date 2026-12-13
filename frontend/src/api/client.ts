import type {
  AgentItem,
  AgentRunDetail,
  AgentRunSummary,
  AgentVersionComparisonResponse,
  BenchmarkRunItem,
  CreateAgentPayload,
  CreateDatasetPayload,
  CreateReviewPayload,
  CreateRunPayload,
  DatasetDetail,
  DatasetSummary,
  EvaluationConfigItem,
  EvaluationItem,
  HallucinationMetricsResponse,
  HealthResponse,
  HumanReviewItem,
  LeaderboardEntry,
  OverviewMetricsResponse,
  PaginatedResponse,
  ReadinessResponse,
  ReplayableTraceResponse,
  RunBenchmarkPayload,
  RunEvaluatorComparisonResponse,
  ToolMetricsResponse,
} from "../types/api";

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) || "";

export class ApiError extends Error {
  status: number;
  detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

function buildQuery(params: Record<string, string | number | undefined | null>): string {
  const qs = new URLSearchParams();
  Object.entries(params).forEach(([key, val]) => {
    if (val !== undefined && val !== null && val !== "") {
      qs.set(key, String(val));
    }
  });
  const encoded = qs.toString();
  return encoded ? `?${encoded}` : "";
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
    ...init,
  });

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const data = (await res.json()) as { detail?: string };
      if (data?.detail) {
        detail = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail);
      }
    } catch {
      // Fallback to status text
      detail = res.statusText || detail;
    }
    throw new ApiError(res.status, detail);
  }

  return (await res.json()) as T;
}

export const apiClient = {
  getHealth: () => request<HealthResponse>("/health"),
  getReadiness: () => request<ReadinessResponse>("/ready"),

  // Agents
  listAgents: (params?: { agent_name?: string; page?: number; page_size?: number }) =>
    request<PaginatedResponse<AgentItem>>(
      `/api/v1/agents${buildQuery({
        agent_name: params?.agent_name,
        page: params?.page ?? 1,
        page_size: params?.page_size ?? 100,
      })}`
    ),
  registerAgent: (payload: CreateAgentPayload) =>
    request<AgentItem>("/api/v1/agents", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  // Runs & Traces
  listRuns: (params?: {
    agent_name?: string;
    agent_version?: string;
    status?: string;
    search?: string;
    page?: number;
    page_size?: number;
  }) =>
    request<PaginatedResponse<AgentRunSummary>>(
      `/api/v1/runs${buildQuery({
        agent_name: params?.agent_name,
        agent_version: params?.agent_version,
        status: params?.status,
        search: params?.search,
        page: params?.page ?? 1,
        page_size: params?.page_size ?? 20,
      })}`
    ),
  createRun: (payload: CreateRunPayload) =>
    request<AgentRunDetail>("/api/v1/runs", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getRunDetail: (runId: string) => request<AgentRunDetail>(`/api/v1/runs/${runId}`),
  getRunTrace: (runId: string) => request<ReplayableTraceResponse>(`/api/v1/runs/${runId}/trace`),

  // Evaluations & Comparison
  listEvaluations: (params?: {
    run_id?: string;
    evaluator_type?: string;
    status?: string;
    page?: number;
    page_size?: number;
  }) =>
    request<PaginatedResponse<EvaluationItem>>(
      `/api/v1/evaluations${buildQuery({
        run_id: params?.run_id,
        evaluator_type: params?.evaluator_type,
        status: params?.status,
        page: params?.page ?? 1,
        page_size: params?.page_size ?? 50,
      })}`
    ),
  compareRunEvaluators: (runId: string) =>
    request<RunEvaluatorComparisonResponse>(`/api/v1/evaluations/compare/${runId}`),
  triggerEvaluation: (runId: string, evaluatorTypes?: string[]) =>
    request<EvaluationItem[]>(`/api/v1/evaluations/run/${runId}`, {
      method: "POST",
      body: JSON.stringify({ evaluator_types: evaluatorTypes ?? null }),
    }),
  listEvaluationConfigs: () => request<EvaluationConfigItem[]>("/api/v1/evaluations/configs"),

  // Human Reviews
  listReviews: (params?: {
    evaluation_id?: string;
    run_id?: string;
    review_status?: string;
    page?: number;
    page_size?: number;
  }) =>
    request<PaginatedResponse<HumanReviewItem>>(
      `/api/v1/reviews${buildQuery({
        evaluation_id: params?.evaluation_id,
        run_id: params?.run_id,
        review_status: params?.review_status,
        page: params?.page ?? 1,
        page_size: params?.page_size ?? 50,
      })}`
    ),
  createReview: (payload: CreateReviewPayload) =>
    request<HumanReviewItem>("/api/v1/reviews", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  // Analytics & Leaderboard
  getOverviewMetrics: (params?: {
    agent_name?: string;
    agent_version?: string;
    dataset_id?: string;
  }) =>
    request<OverviewMetricsResponse>(
      `/api/v1/metrics/overview${buildQuery({
        agent_name: params?.agent_name,
        agent_version: params?.agent_version,
        dataset_id: params?.dataset_id,
      })}`
    ),
  getToolMetrics: (params?: { agent_name?: string; agent_version?: string }) =>
    request<ToolMetricsResponse>(
      `/api/v1/metrics/tools${buildQuery({
        agent_name: params?.agent_name,
        agent_version: params?.agent_version,
      })}`
    ),
  getHallucinationMetrics: (params?: {
    agent_name?: string;
    agent_version?: string;
    dataset_id?: string;
  }) =>
    request<HallucinationMetricsResponse>(
      `/api/v1/metrics/hallucinations${buildQuery({
        agent_name: params?.agent_name,
        agent_version: params?.agent_version,
        dataset_id: params?.dataset_id,
      })}`
    ),
  getLeaderboard: (params?: {
    agent_name?: string;
    agent_version?: string;
    dataset_id?: string;
  }) =>
    request<LeaderboardEntry[]>(
      `/api/v1/leaderboard${buildQuery({
        agent_name: params?.agent_name,
        agent_version: params?.agent_version,
        dataset_id: params?.dataset_id,
      })}`
    ),
  compareAgentVersions: (params: {
    agent_name: string;
    base_version: string;
    target_version: string;
    dataset_id?: string;
  }) =>
    request<AgentVersionComparisonResponse>(
      `/api/v1/leaderboard/compare${buildQuery({
        agent_name: params.agent_name,
        base_version: params.base_version,
        target_version: params.target_version,
        dataset_id: params.dataset_id,
      })}`
    ),

  // Datasets & Benchmarks
  listDatasets: (datasetName?: string) =>
    request<DatasetSummary[]>(`/api/v1/datasets${buildQuery({ dataset_name: datasetName })}`),
  getDataset: (datasetId: string) => request<DatasetDetail>(`/api/v1/datasets/${datasetId}`),
  createDataset: (payload: CreateDatasetPayload) =>
    request<DatasetDetail>("/api/v1/datasets", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  exportDataset: (datasetId: string) =>
    request<Record<string, unknown>>(`/api/v1/datasets/${datasetId}/export`),
  runBenchmark: (payload: RunBenchmarkPayload) =>
    request<BenchmarkRunItem>("/api/v1/benchmarks/run", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listBenchmarkRuns: (params?: { dataset_id?: string; agent_id?: string; agent_version?: string }) =>
    request<BenchmarkRunItem[]>(
      `/api/v1/benchmarks/runs${buildQuery({
        dataset_id: params?.dataset_id,
        agent_id: params?.agent_id,
        agent_version: params?.agent_version,
      })}`
    ),
};
