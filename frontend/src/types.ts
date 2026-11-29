export interface ArmStats {
  variant: string;
  total: number;
  successful: number;
  failed: number;
  infra_errors: number;
  success_rate: number | null;
  avg_steps: number | null;
  avg_tokens: number | null;
}

export interface LocalStats {
  source: string;
  experiment_type: string;
  total_runs: number;
  completed_runs: number;
  successful: number;
  failed: number;
  infra_errors: number;
  success_rate: number | null;
  avg_steps: number | null;
  avg_tokens: number | null;
  mock_runs_excluded: number;
  arms: {
    control: ArmStats;
    treatment: ArmStats;
  };
}

export interface RunSummary {
  run_id: string;
  batch_id: string | null;
  experiment_type: string;
  flag_name: string | null;
  variant: string | null;
  served_docs: string | null;
  model: string;
  status: string;
  failure_reason: string | null;
  verifier_reason: string | null;
  steps: number;
  input_tokens: number;
  output_tokens: number;
  total_tokens: number;
  latency_ms: number;
  agent_summary: string | null;
  is_mock: boolean;
  exposure_sent: boolean;
  events_sent: Array<{ event: string; identifier: string; value: number | null }>;
  created_at: string;
  finished_at: string | null;
}

export interface RunStep {
  id: number;
  run_id: string;
  step_number: number;
  tool_name: string;
  tool_args: Record<string, unknown>;
  tool_response: string;
  response_status: number | null;
  input_tokens: number;
  output_tokens: number;
  total_tokens: number;
  latency_ms: number;
  created_at: string;
}

export interface ApiRequestLog {
  id: number;
  run_id: string | null;
  method: string;
  path: string;
  query: string | null;
  request_headers: Record<string, string>;
  request_body: string | null;
  status_code: number;
  response_body: string;
  latency_ms: number;
  created_at: string;
}

export interface RunDetail extends RunSummary {
  transcript_steps: RunStep[];
  api_requests: ApiRequestLog[];
}

export interface ExperimentBatch {
  batch_id: string;
  experiment_type: string;
  flag_name: string;
  flagsmith_experiment_id: string | null;
  requested_runs: number;
  completed_runs: number;
  status: string;
  is_mock: boolean;
  created_at: string;
  finished_at: string | null;
}

export interface OverviewResponse {
  real_stats: LocalStats;
  aa_stats: LocalStats;
  all_stats: LocalStats;
  recent_runs: RunSummary[];
  batches: ExperimentBatch[];
  mock_llm: boolean;
}

export interface ExperimentDescriptor {
  type: "aa" | "real";
  name: string;
  flag_name: string;
  flagsmith_experiment_id: string | null;
  status: string;
  variants: Array<{ key: string; allocation: number; serves: string }>;
  run_count: number;
  local_stats: LocalStats;
}

export interface ExperimentsResponse {
  max_runs: number;
  max_concurrency: number;
  mock_llm: boolean;
  experiments: ExperimentDescriptor[];
  batches: ExperimentBatch[];
}

export interface FlagsmithMetricResult {
  metric_id: number;
  metric_name: string;
  aggregation: string | null;
  direction: string | null;
  expected_direction: string | null;
  variants: Record<string, { n: number; sum: number; sum_squares: number }>;
  inference?: {
    treatment?: Record<string, unknown> | null;
  };
}

export interface ResultsBundle {
  experiment_type: "aa" | "real";
  experiment_id: string | null;
  flag_name: string;
  flagsmith_configured: boolean;
  flagsmith_error: string | null;
  dashboard_url: string | null;
  experiment: Record<string, unknown> | null;
  flagsmith_results: {
    as_of: string | null;
    refresh_requested_at: string | null;
    last_error_at: string | null;
    is_final: boolean;
    srm_p_value: number | null;
    metrics: FlagsmithMetricResult[];
    refresh_cooldown_seconds: number;
  } | null;
  decision: {
    winner: string | null;
    conclusive: boolean;
    headline: string;
    reasons: string[];
    srm_warning: boolean;
  };
  local_stats: LocalStats;
}

export interface DocsComparisonResponse {
  control_html: string;
  treatment_md: string;
  llms_txt: string;
}

export interface SettingsResponse {
  flagsmith: {
    project_id: string | null;
    api_url: string;
    dashboard_url: string;
    environment_key_masked: string;
    has_environment_key: boolean;
    has_admin_api_key: boolean;
    aa_flag_name: string;
    aa_experiment_id: string | null;
    real_flag_name: string;
    real_experiment_id: string | null;
  };
  llm: {
    model: string;
    temperature: number;
    max_agent_steps: number;
    has_gemini_api_key: boolean;
    mock_llm: boolean;
  };
  runner: {
    max_runs: number;
    max_concurrency: number;
    student_api_base_url: string;
    database_path: string;
  };
}
