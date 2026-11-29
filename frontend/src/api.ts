import type {
  DocsComparisonResponse,
  ExperimentBatch,
  ExperimentsResponse,
  OverviewResponse,
  ResultsBundle,
  RunDetail,
  RunSummary,
  SettingsResponse,
} from "./types";

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(url, {
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    ...init,
  });
  if (!resp.ok) {
    let message = `HTTP ${resp.status}`;
    try {
      const errBody = (await resp.json()) as { detail?: string; error?: { message?: string } };
      message = errBody.detail || errBody.error?.message || message;
    } catch {
      // ignore non-json error bodies
    }
    throw new Error(message);
  }
  return (await resp.json()) as T;
}

export const api = {
  getOverview: () => requestJson<OverviewResponse>("/api/overview"),
  getExperiments: () => requestJson<ExperimentsResponse>("/api/experiments"),
  startExperiment: (type: "aa" | "real", runs: number) =>
    requestJson<{ batch: ExperimentBatch }>(`/api/experiments/${type}/start`, {
      method: "POST",
      body: JSON.stringify({ runs }),
    }),
  getBatchProgress: (batchId: string) =>
    requestJson<{ batch: ExperimentBatch; runs: RunSummary[] }>(
      `/api/experiments/batches/${encodeURIComponent(batchId)}`
    ),
  getRuns: (params?: {
    experiment_type?: string;
    variant?: string;
    status?: string;
    include_mock?: boolean;
  }) => {
    const q = new URLSearchParams();
    if (params?.experiment_type) q.set("experiment_type", params.experiment_type);
    if (params?.variant) q.set("variant", params.variant);
    if (params?.status) q.set("status", params.status);
    if (params?.include_mock !== undefined) q.set("include_mock", String(params.include_mock));
    const qs = q.toString();
    return requestJson<{ runs: RunSummary[]; count: number }>(`/api/runs${qs ? `?${qs}` : ""}`);
  },
  getRunDetail: (runId: string) =>
    requestJson<{ run: RunDetail }>(`/api/runs/${encodeURIComponent(runId)}`),
  getResults: (type: "aa" | "real") => requestJson<ResultsBundle>(`/api/results/${type}`),
  refreshResults: (type: "aa" | "real") =>
    requestJson<{ status: string }>(`/api/results/${type}/refresh`, { method: "POST" }),
  verifyRollout: (count = 2) =>
    requestJson<{ runs: RunSummary[] }>("/api/rollout/verify", {
      method: "POST",
      body: JSON.stringify({ count }),
    }),
  getDocsComparison: () => requestJson<DocsComparisonResponse>("/api/docs/comparison"),
  getSettings: () => requestJson<SettingsResponse>("/api/settings"),
};
