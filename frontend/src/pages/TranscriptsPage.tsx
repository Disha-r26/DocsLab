import React, { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  RefreshCw,
  ShieldCheck,
  XCircle,
} from "lucide-react";

import { api } from "../api";
import { StatusBadge } from "../components/StatusBadge";
import type { RunDetail, RunStep, RunSummary } from "../types";

function describeStepHuman(step: RunStep, servedDocs: string | null): { title: string; detail: string } {
  if (step.tool_name === "fetch_documentation") {
    const path = typeof step.tool_args?.path === "string" ? step.tool_args.path : "";
    if (!path || path === "/") {
      return servedDocs === "treatment"
        ? {
            title: "Opened the AI navigation guide (llms.txt)",
            detail: "Looked at the structured documentation index to locate endpoints and guides.",
          }
        : {
            title: "Opened the Traditional HTML documentation",
            detail: "Read the classic reference tables covering endpoints, parameters, and status codes.",
          };
    }
    return {
      title: `Opened documentation page "${path}"`,
      detail:
        step.response_status === 200
          ? "Retrieved the detailed Markdown reference with copy-paste examples and error fixes."
          : `Requested "${path}", which was not found (${step.response_status ?? "error"}).`,
    };
  }

  if (step.tool_name === "make_api_request") {
    const method = String(step.tool_args?.method || "REQUEST").toUpperCase();
    const path = String(step.tool_args?.path || "/");
    if (method === "POST" && path.includes("/students")) {
      return {
        title: "Submitted request to register Rahul",
        detail:
          step.response_status === 201
            ? "StudentAPI accepted the registration and created a new student record (201 Created)."
            : `StudentAPI rejected the request with status ${step.response_status ?? "error"}.`,
      };
    }
    if (method === "GET" && path.includes("/students/")) {
      return {
        title: "Fetched Rahul's saved student record",
        detail:
          step.response_status === 200
            ? "Retrieved the stored record to confirm name, email, and branch matched (200 OK)."
            : `Lookup failed with status ${step.response_status ?? "error"}.`,
      };
    }
    return {
      title: `Called ${method} ${path}`,
      detail: `Received response status ${step.response_status ?? "unknown"}.`,
    };
  }

  return {
    title: `Used tool ${step.tool_name}`,
    detail: `Completed with status ${step.response_status ?? "ok"}.`,
  };
}

export const TranscriptsPage: React.FC = () => {
  const [searchParams, setSearchParams] = useSearchParams();
  const selectedId = searchParams.get("run");

  const [runs, setRuns] = useState<RunSummary[]>([]);
  const [detail, setDetail] = useState<RunDetail | null>(null);
  const [expFilter, setExpFilter] = useState("");
  const [variantFilter, setVariantFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [detailLoading, setDetailLoading] = useState(false);
  const [showTech, setShowTech] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadRuns = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.getRuns({
        experiment_type: expFilter || undefined,
        variant: variantFilter || undefined,
        status: statusFilter || undefined,
        include_mock: true,
      });
      setRuns(res.runs);
      if (!selectedId && res.runs.length > 0) {
        setSearchParams({ run: res.runs[0].run_id }, { replace: true });
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load agent activity");
    } finally {
      setLoading(false);
    }
  }, [expFilter, variantFilter, statusFilter, selectedId, setSearchParams]);

  useEffect(() => {
    void loadRuns();
  }, [loadRuns]);

  useEffect(() => {
    if (!selectedId) {
      setDetail(null);
      return;
    }
    setDetailLoading(true);
    setShowTech(false);
    api
      .getRunDetail(selectedId)
      .then((res) => setDetail(res.run))
      .catch(() => setDetail(null))
      .finally(() => setDetailLoading(false));
  }, [selectedId]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-white">Agent Activity</h1>
          <p className="mt-1 text-sm text-slate-400">
            See which documentation each AI agent received, every action it took, and whether it succeeded.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void loadRuns()}
          className="inline-flex items-center gap-1.5 rounded-xl border border-[#243561] bg-[#0B142C] px-3.5 py-2 text-xs font-medium text-slate-300 hover:bg-[#132044]"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh
        </button>
      </div>

      {/* Filters */}
      <div className="navy-card flex flex-wrap gap-3 rounded-2xl p-4 text-xs">
        <select
          value={expFilter}
          onChange={(e) => setExpFilter(e.target.value)}
          className="rounded-xl border border-[#243561] bg-[#081024] px-3 py-2 text-slate-200"
        >
          <option value="">All Studies</option>
          <option value="real">Main A/B Experiment</option>
          <option value="aa">Reliability Check (A/A)</option>
          <option value="single">Single Test Runs</option>
          <option value="verify_rollout">Rollout Verification</option>
        </select>
        <select
          value={variantFilter}
          onChange={(e) => setVariantFilter(e.target.value)}
          className="rounded-xl border border-[#243561] bg-[#081024] px-3 py-2 text-slate-200"
        >
          <option value="">All Documentation Formats</option>
          <option value="control">Traditional docs</option>
          <option value="treatment">AI-friendly docs</option>
        </select>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-xl border border-[#243561] bg-[#081024] px-3 py-2 text-slate-200"
        >
          <option value="">All Outcomes</option>
          <option value="success">Completed</option>
          <option value="failed">Did not complete</option>
          <option value="infra_error">Service error</option>
        </select>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-4 text-sm text-rose-200">{error}</div>
      )}

      <div className="grid gap-6 lg:grid-cols-12">
        {/* Run Cards List */}
        <div className="navy-card rounded-2xl p-4 lg:col-span-5">
          <div className="mb-3 px-1 text-xs font-semibold uppercase tracking-wider text-slate-400">
            Agent Runs ({runs.length})
          </div>
          {runs.length === 0 ? (
            <div className="rounded-xl border border-dashed border-[#26396B] p-8 text-center text-sm text-slate-400">
              No agent runs match these filters yet.
            </div>
          ) : (
            <div className="max-h-[680px] space-y-2.5 overflow-y-auto pr-1">
              {runs.map((r) => (
                <button
                  key={r.run_id}
                  type="button"
                  onClick={() => setSearchParams({ run: r.run_id })}
                  className={`w-full rounded-xl border p-3.5 text-left transition ${
                    selectedId === r.run_id
                      ? "border-cyan-400/60 bg-indigo-600/20 shadow-sm"
                      : "border-[#1E2D52] bg-[#081024]/70 hover:border-[#324B85]"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <StatusBadge value={r.status} />
                    <StatusBadge
                      value={r.served_docs || r.variant}
                      labelOverride={
                        r.served_docs === "treatment" ? "AI-friendly docs" : "Traditional docs"
                      }
                    />
                  </div>
                  <div className="mt-2.5 text-sm font-medium text-slate-100">
                    Register Rahul &amp; confirm profile
                  </div>
                  <div className="mt-1.5 flex items-center justify-between text-xs text-slate-400">
                    <span>
                      {r.steps} actions · {r.total_tokens.toLocaleString()} AI tokens
                    </span>
                    <span className="font-mono text-[10px] text-slate-500">{r.run_id}</span>
                  </div>
                </button>
              ))}
            </div>
          )}
        </div>

        {/* Human-Readable Timeline */}
        <div className="navy-card rounded-2xl p-6 lg:col-span-7">
          {!selectedId ? (
            <div className="flex h-64 items-center justify-center text-sm text-slate-400">
              Select an agent run on the left to inspect its timeline.
            </div>
          ) : detailLoading ? (
            <div className="flex h-64 items-center justify-center text-sm text-slate-400">
              Loading agent timeline…
            </div>
          ) : !detail ? (
            <div className="text-sm text-rose-300">Could not load this agent run.</div>
          ) : (
            <div className="space-y-6">
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[#182447] pb-4">
                <div>
                  <div className="flex items-center gap-2">
                    <StatusBadge value={detail.status} />
                    <StatusBadge
                      value={detail.served_docs || detail.variant}
                      labelOverride={
                        detail.served_docs === "treatment" ? "AI-friendly docs" : "Traditional docs"
                      }
                    />
                    {detail.is_mock && <StatusBadge value="mock" />}
                  </div>
                  <h2 className="mt-2.5 text-lg font-bold text-white">
                    Task: Register Rahul (CSE) and confirm saved profile
                  </h2>
                  <p className="mt-1 text-xs text-slate-400">
                    Actions taken: <strong className="text-slate-200">{detail.steps}</strong> · AI usage:{" "}
                    <strong className="text-slate-200">{detail.total_tokens.toLocaleString()} tokens</strong> · Duration:{" "}
                    <strong className="text-slate-200">{(detail.latency_ms / 1000).toFixed(1)}s</strong>
                  </p>
                </div>
              </div>

              {/* Outcome Verification */}
              <div
                className={`rounded-xl border p-4 ${
                  detail.status === "success"
                    ? "border-emerald-400/30 bg-emerald-500/10"
                    : "border-rose-400/30 bg-rose-500/10"
                }`}
              >
                <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-white">
                  {detail.status === "success" ? (
                    <CheckCircle2 className="h-4 w-4 text-emerald-300" />
                  ) : (
                    <XCircle className="h-4 w-4 text-rose-300" />
                  )}
                  Independent Outcome Check
                </div>
                <p className="mt-1.5 text-sm text-slate-100">
                  {detail.status === "success"
                    ? "Verified: the system confirmed Rahul was created via the API and retrieved afterward with matching details."
                    : detail.verifier_reason || "This run did not complete the task."}
                </p>
                {detail.agent_summary && (
                  <p className="mt-2 border-t border-white/10 pt-2 text-xs text-slate-300">
                    Agent summary: “{detail.agent_summary}”
                  </p>
                )}
              </div>

              {/* Readable Timeline */}
              <div>
                <h3 className="mb-3 text-xs font-semibold uppercase tracking-wider text-slate-400">
                  Action Timeline ({detail.transcript_steps.length} steps)
                </h3>
                <ol className="space-y-3">
                  {detail.transcript_steps.map((step) => {
                    const human = describeStepHuman(step, detail.served_docs);
                    return (
                      <li
                        key={step.id}
                        className="rounded-xl border border-[#22325C] bg-[#081024]/75 p-4"
                      >
                        <div className="flex items-start justify-between gap-2">
                          <div className="text-sm font-semibold text-white">
                            <span className="mr-2 text-cyan-300">Step {step.step_number}.</span>
                            {human.title}
                          </div>
                          <span className="shrink-0 text-xs text-slate-400">
                            {step.total_tokens.toLocaleString()} tokens
                          </span>
                        </div>
                        <p className="mt-1 text-xs leading-relaxed text-slate-300">{human.detail}</p>
                      </li>
                    );
                  })}
                </ol>
              </div>

              {/* Expandable Technical Details */}
              <div className="border-t border-[#182447] pt-4">
                <button
                  type="button"
                  onClick={() => setShowTech((v) => !v)}
                  className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-400 hover:text-cyan-300"
                >
                  {showTech ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
                  {showTech
                    ? "Hide technical details (raw tool calls & HTTP logs)"
                    : "Show technical details (raw tool calls & HTTP logs)"}
                </button>

                {showTech && (
                  <div className="mt-4 space-y-4">
                    <div className="rounded-xl border border-[#1E2D52] bg-[#070D1D] p-3 font-mono text-[11px] text-slate-400 space-y-1">
                      <div>run_id: {detail.run_id}</div>
                      <div>experiment_type: {detail.experiment_type} · flag: {detail.flag_name || "—"}</div>
                      <div>assigned_variant: {detail.variant || "—"} · docs_served: {detail.served_docs || "—"}</div>
                      <div>model: {detail.model} · exposure_sent: {String(detail.exposure_sent)}</div>
                      <div className="flex items-center gap-1 text-emerald-300/90">
                        <ShieldCheck className="h-3.5 w-3.5" />
                        verifier_reason: {detail.verifier_reason}
                      </div>
                    </div>

                    <div className="space-y-2">
                      <div className="text-xs font-semibold text-slate-300">Raw Tool Invocations</div>
                      {detail.transcript_steps.map((s) => (
                        <div key={s.id} className="rounded-lg border border-[#1E2D52] bg-[#070D1D] p-3 text-[11px]">
                          <div className="font-mono text-indigo-300">
                            step {s.step_number}: {s.tool_name} (status={s.response_status}, {s.latency_ms}ms)
                          </div>
                          <pre className="mt-1 overflow-x-auto text-slate-400">
                            args: {JSON.stringify(s.tool_args)}
                          </pre>
                          <pre className="mt-1 max-h-32 overflow-auto text-slate-500">{s.tool_response}</pre>
                        </div>
                      ))}
                    </div>

                    <div className="space-y-2">
                      <div className="text-xs font-semibold text-slate-300">
                        StudentAPI Request Log ({detail.api_requests.length})
                      </div>
                      {detail.api_requests.map((req) => (
                        <div key={req.id} className="rounded-lg border border-[#1E2D52] bg-[#070D1D] p-3 font-mono text-[11px]">
                          <div className="text-slate-200">
                            #{req.id} {req.method} {req.path} → HTTP {req.status_code} ({req.latency_ms}ms)
                          </div>
                          {req.request_body && <pre className="mt-1 text-slate-400">req: {req.request_body}</pre>}
                          <pre className="mt-1 text-slate-300">resp: {req.response_body}</pre>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
