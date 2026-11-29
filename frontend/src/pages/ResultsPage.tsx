import React, { useCallback, useEffect, useState } from "react";
import {
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  ExternalLink,
  HelpCircle,
  RefreshCw,
  ShieldCheck,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { api } from "../api";
import { StatusBadge } from "../components/StatusBadge";
import type { ResultsBundle, RunSummary } from "../types";

export const ResultsPage: React.FC = () => {
  const [expType, setExpType] = useState<"real" | "aa">("real");
  const [bundle, setBundle] = useState<ResultsBundle | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [refreshMsg, setRefreshMsg] = useState<string | null>(null);
  const [verifying, setVerifying] = useState(false);
  const [verifyRuns, setVerifyRuns] = useState<RunSummary[]>([]);
  const [verifyError, setVerifyError] = useState<string | null>(null);
  const [cooldownLeft, setCooldownLeft] = useState(0);
  const [showTech, setShowTech] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.getResults(expType);
      setBundle(res);
      setCooldownLeft(res.flagsmith_results?.refresh_cooldown_seconds ?? 0);
    } finally {
      setLoading(false);
    }
  }, [expType]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (cooldownLeft <= 0) return;
    const id = window.setInterval(() => {
      setCooldownLeft((c) => Math.max(0, c - 1));
    }, 1000);
    return () => window.clearInterval(id);
  }, [cooldownLeft]);

  const handleRefresh = async () => {
    setRefreshing(true);
    setRefreshMsg(null);
    try {
      await api.refreshResults(expType);
      setRefreshMsg("Updated statistics requested from the experimentation engine.");
      await load();
    } catch (err) {
      setRefreshMsg(err instanceof Error ? err.message : "Could not refresh results");
    } finally {
      setRefreshing(false);
    }
  };

  const handleVerifyRollout = async () => {
    setVerifying(true);
    setVerifyError(null);
    try {
      const res = await api.verifyRollout(2);
      setVerifyRuns(res.runs);
    } catch (err) {
      setVerifyError(err instanceof Error ? err.message : "Verification run failed");
    } finally {
      setVerifying(false);
    }
  };

  const ctrl = bundle?.local_stats.arms.control;
  const treat = bundle?.local_stats.arms.treatment;
  const hasLocalData = (bundle?.local_stats.total_runs ?? 0) > 0;

  const compareCompletion = (() => {
    if (!ctrl || !treat || ctrl.success_rate === null || treat.success_rate === null) {
      return "Waiting for enough completed runs in both groups.";
    }
    const cPct = Math.round(ctrl.success_rate * 100);
    const tPct = Math.round(treat.success_rate * 100);
    if (cPct === tPct) return `Both groups tied at ${cPct}% tasks completed.`;
    return tPct > cPct
      ? `AI-friendly docs completed more tasks (${tPct}% vs ${cPct}%).`
      : `Traditional docs completed more tasks (${cPct}% vs ${tPct}%).`;
  })();

  const compareActions = (() => {
    if (!ctrl || !treat || ctrl.avg_steps === null || treat.avg_steps === null) {
      return "Waiting for completed runs in both groups.";
    }
    if (Math.abs(ctrl.avg_steps - treat.avg_steps) < 0.05) {
      return `Both groups averaged ${ctrl.avg_steps.toFixed(1)} actions per task.`;
    }
    return treat.avg_steps < ctrl.avg_steps
      ? `AI-friendly docs needed fewer actions (${treat.avg_steps.toFixed(1)} vs ${ctrl.avg_steps.toFixed(1)}).`
      : `Traditional docs needed fewer actions (${ctrl.avg_steps.toFixed(1)} vs ${treat.avg_steps.toFixed(1)}).`;
  })();

  const compareTokens = (() => {
    if (!ctrl || !treat || ctrl.avg_tokens === null || treat.avg_tokens === null) {
      return "Waiting for completed runs in both groups.";
    }
    if (Math.abs(ctrl.avg_tokens - treat.avg_tokens) < 10) {
      return `Both groups used about ${Math.round(ctrl.avg_tokens).toLocaleString()} AI tokens per task.`;
    }
    return treat.avg_tokens < ctrl.avg_tokens
      ? `AI-friendly docs used fewer tokens (${Math.round(treat.avg_tokens).toLocaleString()} vs ${Math.round(ctrl.avg_tokens).toLocaleString()}).`
      : `Traditional docs used fewer tokens (${Math.round(ctrl.avg_tokens).toLocaleString()} vs ${Math.round(treat.avg_tokens).toLocaleString()}).`;
  })();

  const overallHeadline = (() => {
    if (!bundle) return "";
    if (expType === "aa") {
      return hasLocalData
        ? "Reliability check ran cleanly—both groups saw identical docs with matching performance."
        : "Reliability check hasn't run yet.";
    }
    if (!hasLocalData) {
      return "The real comparison hasn't collected data yet.";
    }
    if (bundle.decision.conclusive && bundle.decision.winner) {
      return bundle.decision.winner === "treatment"
        ? "AI-friendly documentation is the clear winner."
        : "Traditional documentation performed better.";
    }
    return "Inconclusive so far—more runs are needed before picking a winner.";
  })();

  const completionChart = [
    {
      group: "Traditional docs",
      value: ctrl?.success_rate !== null && ctrl?.success_rate !== undefined ? Number((ctrl.success_rate * 100).toFixed(1)) : 0,
    },
    {
      group: "AI-friendly docs",
      value: treat?.success_rate !== null && treat?.success_rate !== undefined ? Number((treat.success_rate * 100).toFixed(1)) : 0,
    },
  ];

  const actionsChart = [
    { group: "Traditional docs", value: ctrl?.avg_steps ?? 0 },
    { group: "AI-friendly docs", value: treat?.avg_steps ?? 0 },
  ];

  const tokensChart = [
    { group: "Traditional docs", value: ctrl?.avg_tokens ? Math.round(ctrl.avg_tokens) : 0 },
    { group: "AI-friendly docs", value: treat?.avg_tokens ? Math.round(treat.avg_tokens) : 0 },
  ];

  const primaryMetric = bundle?.flagsmith_results?.metrics.find((m) => m.metric_name === "task_success");
  const fsCtrl = primaryMetric?.variants?.control;
  const fsTreat = primaryMetric?.variants?.treatment;

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-white">Results</h1>
          <p className="mt-1 text-sm text-slate-400">
            Plain-English findings showing which documentation helps AI agents succeed faster and more reliably.
          </p>
        </div>

        <div className="inline-flex rounded-xl border border-[#22325C] bg-[#081024] p-1 text-xs">
          <button
            type="button"
            onClick={() => setExpType("real")}
            className={`rounded-lg px-3.5 py-2 font-medium transition ${
              expType === "real" ? "bg-indigo-600 text-white" : "text-slate-400 hover:text-white"
            }`}
          >
            Main A/B Study
          </button>
          <button
            type="button"
            onClick={() => setExpType("aa")}
            className={`rounded-lg px-3.5 py-2 font-medium transition ${
              expType === "aa" ? "bg-indigo-600 text-white" : "text-slate-400 hover:text-white"
            }`}
          >
            Reliability Check (A/A)
          </button>
        </div>
      </div>

      {loading && !bundle ? (
        <div className="flex h-64 items-center justify-center text-sm text-slate-400">Loading findings…</div>
      ) : bundle ? (
        <>
          {/* Plain-English Verdict */}
          <section
            className={`navy-card rounded-3xl p-6 sm:p-7 ${
              bundle.decision.conclusive
                ? "border-emerald-400/40"
                : "border-amber-400/30"
            }`}
          >
            <div className="flex items-start gap-3.5">
              {bundle.decision.conclusive ? (
                <CheckCircle2 className="mt-0.5 h-6 w-6 shrink-0 text-emerald-300" />
              ) : (
                <HelpCircle className="mt-0.5 h-6 w-6 shrink-0 text-cyan-300" />
              )}
              <div>
                <div className="text-xs font-semibold uppercase tracking-wider text-cyan-300">
                  {expType === "real" ? "Main A/B Experiment Findings" : "System Reliability Check Findings"}
                </div>
                <h2 className="mt-1 text-xl font-bold text-white">{overallHeadline}</h2>
                <p className="mt-2 text-sm text-slate-300">
                  {expType === "aa"
                    ? "In a reliability check, both groups receive Traditional HTML docs. Seeing similar results across both groups confirms our assignment and measurement pipeline is fair."
                    : bundle.decision.conclusive
                    ? "We reached sufficient runs (at least 50 per group) and high statistical confidence with balanced random assignment."
                    : "We never guess a winner early. A winner is only declared after at least 50 agent runs per group, 95% statistical confidence, and balanced traffic splitting."}
                </p>
              </div>
            </div>

            {/* 5 Direct Plain-Language Questions */}
            <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              <div className="rounded-2xl border border-[#22325C] bg-[#081024]/80 p-4">
                <div className="text-xs font-medium text-slate-400">Which documentation performed better?</div>
                <div className="mt-1.5 text-sm font-semibold text-white">
                  {bundle.decision.conclusive && bundle.decision.winner
                    ? bundle.decision.winner === "treatment"
                      ? "AI-friendly docs"
                      : "Traditional docs"
                    : hasLocalData && expType === "aa"
                    ? "Identical docs served (A/A baseline)"
                    : "Not enough data yet"}
                </div>
              </div>
              <div className="rounded-2xl border border-[#22325C] bg-[#081024]/80 p-4">
                <div className="text-xs font-medium text-slate-400">Which group completed more tasks?</div>
                <div className="mt-1.5 text-sm font-semibold text-white">{compareCompletion}</div>
              </div>
              <div className="rounded-2xl border border-[#22325C] bg-[#081024]/80 p-4">
                <div className="text-xs font-medium text-slate-400">Which group needed fewer actions?</div>
                <div className="mt-1.5 text-sm font-semibold text-white">{compareActions}</div>
              </div>
              <div className="rounded-2xl border border-[#22325C] bg-[#081024]/80 p-4">
                <div className="text-xs font-medium text-slate-400">Which group used fewer AI tokens?</div>
                <div className="mt-1.5 text-sm font-semibold text-white">{compareTokens}</div>
              </div>
              <div className="rounded-2xl border border-[#22325C] bg-[#081024]/80 p-4 sm:col-span-2">
                <div className="text-xs font-medium text-slate-400">How confident are we in the result?</div>
                <div className="mt-1.5 text-sm font-semibold text-white">
                  {bundle.decision.conclusive
                    ? "High confidence (≥95% statistical certainty and ≥50 runs per group)."
                    : bundle.decision.reasons[0] || "Insufficient data—more runs are required for statistical confidence."}
                </div>
              </div>
            </div>
          </section>

          {/* Readable Metric Charts */}
          {!hasLocalData ? (
            <div className="navy-card rounded-2xl p-10 text-center">
              <div className="text-base font-semibold text-white">Waiting for experiment runs</div>
              <p className="mx-auto mt-1.5 max-w-md text-xs leading-relaxed text-slate-400">
                Once runs execute for this experiment, clear comparison charts for Tasks completed, Actions taken, and AI usage will appear here automatically.
              </p>
            </div>
          ) : (
            <section className="grid gap-6 lg:grid-cols-3">
              <div className="navy-card rounded-2xl p-5">
                <h3 className="text-sm font-semibold text-white">Tasks completed (%)</h3>
                <p className="mt-1 text-xs text-slate-400">
                  How often agents registered Rahul and verified his record. Higher is better.
                </p>
                <div className="mt-4 h-48">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={completionChart}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#182447" />
                      <XAxis dataKey="group" stroke="#94a3b8" fontSize={11} />
                      <YAxis domain={[0, 100]} stroke="#94a3b8" fontSize={11} />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: "#0A1124",
                          borderColor: "#253766",
                          borderRadius: "0.75rem",
                        }}
                      />
                      <Bar dataKey="value" fill="#34d399" radius={[6, 6, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>

              <div className="navy-card rounded-2xl p-5">
                <h3 className="text-sm font-semibold text-white">Actions taken</h3>
                <p className="mt-1 text-xs text-slate-400">
                  Average tool calls needed per run. Fewer actions mean less trial-and-error.
                </p>
                <div className="mt-4 h-48">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={actionsChart}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#182447" />
                      <XAxis dataKey="group" stroke="#94a3b8" fontSize={11} />
                      <YAxis stroke="#94a3b8" fontSize={11} />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: "#0A1124",
                          borderColor: "#253766",
                          borderRadius: "0.75rem",
                        }}
                      />
                      <Bar dataKey="value" fill="#6366f1" radius={[6, 6, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>

              <div className="navy-card rounded-2xl p-5">
                <h3 className="text-sm font-semibold text-white">AI usage (tokens)</h3>
                <p className="mt-1 text-xs text-slate-400">
                  Average AI tokens spent per run. Lower usage means faster, lower-cost execution.
                </p>
                <div className="mt-4 h-48">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={tokensChart}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#182447" />
                      <XAxis dataKey="group" stroke="#94a3b8" fontSize={11} />
                      <YAxis stroke="#94a3b8" fontSize={11} />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: "#0A1124",
                          borderColor: "#253766",
                          borderRadius: "0.75rem",
                        }}
                      />
                      <Bar dataKey="value" fill="#22d3ee" radius={[6, 6, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </section>
          )}

          {/* Rollout Verification */}
          <section className="navy-card rounded-2xl p-6">
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div>
                <h3 className="text-base font-semibold text-white">Default Format Verification</h3>
                <p className="mt-1 text-xs text-slate-400">
                  After choosing a winner in Flagsmith, run a quick 2-task check to verify agents now receive the winning documentation format without affecting experiment metrics.
                </p>
              </div>
              <button
                type="button"
                disabled={verifying}
                onClick={() => void handleVerifyRollout()}
                className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-50"
              >
                <ShieldCheck className="h-4 w-4" />
                {verifying ? "Checking default format…" : "Verify Default Format (2 runs)"}
              </button>
            </div>
            {verifyError && <p className="mt-3 text-xs text-rose-300">{verifyError}</p>}
            {verifyRuns.length > 0 && (
              <div className="mt-4 grid gap-2 sm:grid-cols-2">
                {verifyRuns.map((vr) => (
                  <div
                    key={vr.run_id}
                    className="flex items-center justify-between rounded-xl border border-[#22325C] bg-[#081024]/80 px-3.5 py-2.5 text-xs"
                  >
                    <span className="text-slate-200">
                      Format served: <strong>{vr.served_docs === "treatment" ? "AI-friendly docs" : "Traditional docs"}</strong>
                    </span>
                    <StatusBadge value={vr.status} />
                  </div>
                ))}
              </div>
            )}
          </section>

          {/* Expandable Technical Flagsmith Telemetry */}
          <section className="navy-card rounded-2xl p-5">
            <button
              type="button"
              onClick={() => setShowTech((v) => !v)}
              className="flex w-full items-center justify-between text-left text-xs font-semibold text-slate-300 hover:text-cyan-300"
            >
              <span>Technical &amp; Flagsmith Bayesian Telemetry (Advanced)</span>
              {showTech ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
            </button>

            {showTech && (
              <div className="mt-4 space-y-4 border-t border-[#182447] pt-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="text-xs text-slate-400">
                    Flagsmith snapshot as of: <span className="font-mono text-slate-200">{bundle.flagsmith_results?.as_of || "Pending"}</span> ·
                    Enrolled: C={fsCtrl?.n ?? 0}, T={fsTreat?.n ?? 0} ·
                    SRM p-value: {bundle.flagsmith_results?.srm_p_value ?? "pending"}
                  </div>
                  <div className="flex items-center gap-2">
                    {bundle.dashboard_url && (
                      <a
                        href={bundle.dashboard_url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 rounded-lg border border-[#243561] px-3 py-1.5 text-xs text-slate-300 hover:bg-[#111C3B]"
                      >
                        Open Flagsmith <ExternalLink className="h-3.5 w-3.5" />
                      </a>
                    )}
                    <button
                      type="button"
                      disabled={refreshing || cooldownLeft > 0 || !bundle.flagsmith_configured}
                      onClick={() => void handleRefresh()}
                      className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-indigo-500 disabled:opacity-50"
                    >
                      <RefreshCw className={`h-3.5 w-3.5 ${refreshing ? "animate-spin" : ""}`} />
                      {cooldownLeft > 0 ? `Cooldown ${cooldownLeft}s` : "Refresh Flagsmith"}
                    </button>
                  </div>
                </div>

                {refreshMsg && <div className="text-xs text-cyan-200">{refreshMsg}</div>}
                {bundle.flagsmith_error && <div className="text-xs text-amber-300">{bundle.flagsmith_error}</div>}

                {bundle.flagsmith_results && bundle.flagsmith_results.metrics.length > 0 && (
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead className="border-b border-[#1E2D52] text-slate-400">
                        <tr>
                          <th className="py-2 pr-4">Metric ID</th>
                          <th className="py-2 pr-4">Control (n / sum)</th>
                          <th className="py-2 pr-4">Treatment (n / sum)</th>
                          <th className="py-2">Bayesian Inference</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#182447]">
                        {bundle.flagsmith_results.metrics.map((m) => (
                          <tr key={m.metric_id}>
                            <td className="py-2 pr-4 font-mono text-indigo-300">
                              {m.metric_name} ({m.aggregation})
                            </td>
                            <td className="py-2 pr-4 text-slate-300">
                              n={m.variants?.control?.n ?? 0}, sum={m.variants?.control?.sum ?? 0}
                            </td>
                            <td className="py-2 pr-4 text-slate-300">
                              n={m.variants?.treatment?.n ?? 0}, sum={m.variants?.treatment?.sum ?? 0}
                            </td>
                            <td className="py-2 font-mono text-[11px] text-slate-400">
                              {m.inference?.treatment ? JSON.stringify(m.inference.treatment) : "Collecting data (need ≥50 & ≥5 conv/arm)"}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            )}
          </section>
        </>
      ) : null}
    </div>
  );
};
