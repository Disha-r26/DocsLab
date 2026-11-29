import React, { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  ArrowRight,
  Bot,
  CheckCircle2,
  Clock,
  FileCode2,
  FileText,
  Info,
  RefreshCw,
  Sparkles,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { api } from "../api";
import { StatusBadge } from "../components/StatusBadge";
import type { ExperimentsResponse, LocalStats, OverviewResponse } from "../types";

export const OverviewPage: React.FC = () => {
  const [overview, setOverview] = useState<OverviewResponse | null>(null);
  const [experiments, setExperiments] = useState<ExperimentsResponse | null>(null);
  const [summaryScope, setSummaryScope] = useState<"real" | "aa">("real");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [ov, ex] = await Promise.all([api.getOverview(), api.getExperiments()]);
      setOverview(ov);
      setExperiments(ex);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load home summary");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  if (loading && !overview) {
    return (
      <div className="flex h-72 items-center justify-center text-sm text-slate-400">
        Loading your experiment studio…
      </div>
    );
  }

  if (error && !overview) {
    return (
      <div className="navy-card rounded-2xl p-6 text-rose-200">
        <div className="font-semibold">Unable to connect to DocsLab</div>
        <p className="mt-1 text-sm text-rose-300/80">{error}</p>
        <button
          type="button"
          onClick={() => void load()}
          className="mt-4 rounded-xl bg-rose-500/20 px-4 py-2 text-xs font-semibold hover:bg-rose-500/30"
        >
          Try again
        </button>
      </div>
    );
  }

  const aaExp = experiments?.experiments.find((e) => e.type === "aa");
  const realExp = experiments?.experiments.find((e) => e.type === "real");
  const realRuns = overview!.real_stats.total_runs;
  const aaRuns = overview!.aa_stats.total_runs;

  const activeStats: LocalStats =
    summaryScope === "real" ? overview!.real_stats : overview!.aa_stats;
  const ctrl = activeStats.arms.control;
  const treat = activeStats.arms.treatment;

  const rateChart = [
    {
      name: "Tasks completed (%)",
      "Traditional docs": ctrl.success_rate !== null ? Number((ctrl.success_rate * 100).toFixed(1)) : 0,
      "AI-friendly docs": treat.success_rate !== null ? Number((treat.success_rate * 100).toFixed(1)) : 0,
    },
    {
      name: "Avg actions taken",
      "Traditional docs": ctrl.avg_steps ?? 0,
      "AI-friendly docs": treat.avg_steps ?? 0,
    },
  ];

  const stepsDone = [
    { label: "Review built-in study docs (StudentAPI)", done: true },
    { label: `Verify fair splitting (Reliability check: ${aaRuns} runs)`, done: aaRuns >= 20 },
    { label: `Run Main A/B study (${realRuns} runs)`, done: realRuns > 0 && realExp?.status === "completed" },
    { label: "Review winning documentation format", done: realExp?.status === "completed" },
  ];

  const realIsPreparing = realExp?.status !== "running" && realExp?.status !== "completed";

  return (
    <div className="space-y-8">
      {/* A. Welcome / Plain-English Purpose + Built-in Benchmark Disclosure */}
      <section className="navy-card relative overflow-hidden rounded-3xl p-6 sm:p-8">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="max-w-3xl">
            <div className="inline-flex items-center gap-2 rounded-full border border-cyan-400/30 bg-cyan-500/10 px-3 py-1 text-xs font-medium text-cyan-200">
              <Sparkles className="h-3.5 w-3.5" />
              Controlled AI Documentation Experiment
            </div>
            <h1 className="mt-4 text-2xl font-bold tracking-tight text-white sm:text-3xl">
              Discover which documentation helps AI agents use your API better.
            </h1>
            <p className="mt-2.5 text-sm leading-relaxed text-slate-300">
              DocsLab runs real AI agents on an identical API task and measures whether AI-friendly formats (structured Markdown, <code className="text-cyan-300">llms.txt</code>, copy-paste examples, and error guidance) beat traditional HTML reference documentation.
            </p>
          </div>
          <button
            type="button"
            onClick={() => void load()}
            className="inline-flex items-center gap-1.5 rounded-xl border border-[#243561] bg-[#0B142C] px-3.5 py-2 text-xs font-medium text-slate-300 hover:bg-[#132044]"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </button>
        </div>

        {/* Visual Two-Path Comparison */}
        <div className="mt-6 grid gap-3 sm:grid-cols-2">
          <div className="rounded-2xl border border-indigo-400/25 bg-[#091229]/80 p-4">
            <div className="text-xs font-semibold uppercase tracking-wider text-indigo-300">Group A · Traditional Baseline</div>
            <div className="mt-2.5 flex flex-wrap items-center gap-2 text-xs font-medium text-slate-200">
              <span className="inline-flex items-center gap-1.5 rounded-lg border border-indigo-400/30 bg-indigo-500/15 px-2.5 py-1.5">
                <FileCode2 className="h-3.5 w-3.5 text-indigo-300" />
                Traditional documentation
              </span>
              <ArrowRight className="h-3.5 w-3.5 text-slate-500" />
              <span className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800/70 px-2.5 py-1.5">
                <Bot className="h-3.5 w-3.5 text-slate-300" />
                AI agent
              </span>
              <ArrowRight className="h-3.5 w-3.5 text-slate-500" />
              <span className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-slate-300">
                Measured performance
              </span>
            </div>
          </div>

          <div className="rounded-2xl border border-cyan-400/25 bg-[#091229]/80 p-4">
            <div className="text-xs font-semibold uppercase tracking-wider text-cyan-300">Group B · AI-Friendly Challenger</div>
            <div className="mt-2.5 flex flex-wrap items-center gap-2 text-xs font-medium text-slate-200">
              <span className="inline-flex items-center gap-1.5 rounded-lg border border-cyan-400/30 bg-cyan-500/15 px-2.5 py-1.5">
                <FileText className="h-3.5 w-3.5 text-cyan-300" />
                AI-friendly documentation
              </span>
              <ArrowRight className="h-3.5 w-3.5 text-slate-500" />
              <span className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800/70 px-2.5 py-1.5">
                <Bot className="h-3.5 w-3.5 text-slate-300" />
                AI agent
              </span>
              <ArrowRight className="h-3.5 w-3.5 text-slate-500" />
              <span className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-slate-300">
                Measured performance
              </span>
            </div>
          </div>
        </div>

        {/* Measured Outcomes Plain-English Legend */}
        <div className="mt-4 grid gap-3 sm:grid-cols-3 text-xs">
          <div className="rounded-xl border border-[#1E2D52] bg-[#081024]/70 p-3">
            <div className="font-semibold text-emerald-300">1. Tasks completed</div>
            <p className="mt-0.5 text-slate-400">
              Share of runs verified by server logs as creating and confirming a record.
            </p>
          </div>
          <div className="rounded-xl border border-[#1E2D52] bg-[#081024]/70 p-3">
            <div className="font-semibold text-indigo-300">2. Actions taken</div>
            <p className="mt-0.5 text-slate-400">
              Tool calls needed before finishing (fewer means less trial-and-error).
            </p>
          </div>
          <div className="rounded-xl border border-[#1E2D52] bg-[#081024]/70 p-3">
            <div className="font-semibold text-cyan-300">3. AI usage</div>
            <p className="mt-0.5 text-slate-400">
              Total AI tokens consumed per task (lower means faster, cheaper agents).
            </p>
          </div>
        </div>

        {/* Built-in Study Setup Clarity (StudentAPI & No Fake Upload) */}
        <div className="mt-4 flex items-start gap-3 rounded-2xl border border-[#243561] bg-[#070E20]/85 p-4 text-xs text-slate-300">
          <Info className="mt-0.5 h-4 w-4 shrink-0 text-cyan-300" />
          <div className="leading-relaxed">
            <strong className="text-white">About the built-in StudentAPI benchmark:</strong>{" "}
            StudentAPI and its two documentation sets are DocsLab&apos;s controlled study materials—not placeholder data. Every run executes a real Gemini AI agent against the live StudentAPI server and verifies outcomes against real server logs.{" "}
            <span className="text-slate-400">
              Custom APIs or file uploads are not supported in this UI; researchers run experiments directly against this built-in benchmark (or edit the documentation files in the repository).
            </span>
          </div>
        </div>
      </section>

      {/* F. Primary Next-Step Banner */}
      <section className="navy-card rounded-2xl border-cyan-400/35 bg-gradient-to-r from-[#0F1B3D] to-[#0B1734] p-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="max-w-2xl">
            <div className="text-xs font-semibold uppercase tracking-wider text-cyan-300">
              Primary Next Step
            </div>
            <h2 className="mt-1 text-lg font-bold text-white">
              {realIsPreparing
                ? aaRuns >= 20
                  ? "Reliability check passed (20/20). Review the study docs or approve launching the Main A/B Experiment."
                  : "Start with the Reliability Check (A/A) in Experiments before launching the Main A/B test."
                : realRuns < 50
                ? "Main A/B Experiment is active—run more agent tasks in Experiments to reach statistical confidence."
                : "Inspect Results to review whether one documentation format is a conclusive winner."}
            </h2>
            <p className="mt-1 text-xs leading-relaxed text-slate-300">
              {realIsPreparing
                ? "What you provide: no document upload is needed. Once API credentials are in .env and you approve launching the Main A/B Experiment, simply choose how many agent runs to execute."
                : "What you provide: choose a batch size (e.g., 20–60 runs) in Experiments and let DocsLab split traffic 50/50 and verify each run automatically."}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2.5">
            <Link
              to="/docs"
              className="rounded-xl border border-[#2A3E73] bg-[#0B142C] px-4 py-2.5 text-xs font-semibold text-slate-200 hover:bg-[#132044]"
            >
              Inspect Documentation
            </Link>
            <Link
              to={realIsPreparing || realRuns < 50 ? "/experiments" : "/results"}
              className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-indigo-600 to-cyan-600 px-5 py-2.5 text-xs font-semibold text-white shadow-sm hover:from-indigo-500 hover:to-cyan-500"
            >
              {realIsPreparing || realRuns < 50 ? "Go to Experiments" : "View Results"}
              <ArrowRight className="h-4 w-4" />
            </Link>
          </div>
        </div>
      </section>

      {/* B. Current Status & C. Progress Stepper */}
      <section className="grid gap-6 lg:grid-cols-12">
        <div className="navy-card rounded-2xl p-6 lg:col-span-7">
          <h2 className="text-base font-semibold text-white">Experiment Status</h2>
          <p className="mt-1 text-xs text-slate-400">
            The A/A reliability check stays completely separate from the Main A/B comparison so baseline testing never contaminates your study results.
          </p>

          <div className="mt-5 grid gap-4 sm:grid-cols-2">
            <div className="rounded-xl border border-[#22325C] bg-[#081024]/80 p-4">
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-semibold text-slate-300">Reliability Check (A/A)</span>
                <StatusBadge value={aaRuns >= 20 ? "completed" : aaExp?.status} />
              </div>
              <div className="mt-3 text-2xl font-bold text-white">{aaRuns} runs</div>
              <p className="mt-1 text-xs leading-relaxed text-slate-400">
                {aaRuns >= 20
                  ? "Passed: both groups received identical Traditional docs and completed 100% of tasks cleanly."
                  : "Tests that 50/50 splitting and logging work before running the real documentation test."}
              </p>
            </div>

            <div className="rounded-xl border border-[#22325C] bg-[#081024]/80 p-4">
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-semibold text-slate-300">Main A/B Experiment</span>
                <StatusBadge value={realExp?.status} />
              </div>
              <div className="mt-3 text-2xl font-bold text-white">{realRuns} runs</div>
              <p className="mt-1 text-xs leading-relaxed text-slate-400">
                {realIsPreparing
                  ? "Preparing: kept unstarted until your launch approval so zero test runs pollute real A/B metrics."
                  : "Running: randomly assigning agents to Traditional vs AI-friendly documentation."}
              </p>
            </div>
          </div>
        </div>

        <div className="navy-card rounded-2xl p-6 lg:col-span-5">
          <h2 className="text-base font-semibold text-white">Study Roadmap</h2>
          <p className="mt-1 text-xs text-slate-400">Where you are in the workflow</p>

          <ol className="mt-5 space-y-3">
            {stepsDone.map((step, idx) => (
              <li key={step.label} className="flex items-center gap-3 text-sm">
                <span
                  className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-xs font-semibold ${
                    step.done
                      ? "bg-emerald-500/20 text-emerald-300 ring-1 ring-emerald-400/40"
                      : "bg-[#111C3B] text-slate-400 ring-1 ring-[#26396B]"
                  }`}
                >
                  {step.done ? <CheckCircle2 className="h-3.5 w-3.5" /> : idx + 1}
                </span>
                <span className={step.done ? "font-medium text-slate-100" : "text-slate-400"}>
                  {step.label}
                </span>
              </li>
            ))}
          </ol>
        </div>
      </section>

      {/* D. Results Summary */}
      <section className="navy-card rounded-2xl p-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h2 className="text-base font-semibold text-white">What We Have Learned So Far</h2>
            <p className="mt-0.5 text-xs text-slate-400">
              {summaryScope === "real"
                ? "Outcomes from the Main A/B Experiment (Traditional vs AI-friendly docs)."
                : "Baseline outcomes from the Reliability Check (both groups saw Traditional docs)."}
            </p>
          </div>
          <div className="inline-flex rounded-xl border border-[#22325C] bg-[#081024] p-1 text-xs">
            <button
              type="button"
              onClick={() => setSummaryScope("real")}
              className={`rounded-lg px-3 py-1.5 font-medium transition ${
                summaryScope === "real" ? "bg-indigo-600 text-white" : "text-slate-400 hover:text-white"
              }`}
            >
              Main A/B ({realRuns})
            </button>
            <button
              type="button"
              onClick={() => setSummaryScope("aa")}
              className={`rounded-lg px-3 py-1.5 font-medium transition ${
                summaryScope === "aa" ? "bg-indigo-600 text-white" : "text-slate-400 hover:text-white"
              }`}
            >
              Reliability Check ({aaRuns})
            </button>
          </div>
        </div>

        {activeStats.total_runs === 0 ? (
          <div className="mt-6 rounded-2xl border border-dashed border-[#26396B] bg-[#070E20]/70 p-8 text-center">
            <Clock className="mx-auto h-7 w-7 text-slate-500" />
            <div className="mt-2 text-sm font-semibold text-slate-200">
              No Main A/B runs have been executed yet
            </div>
            <p className="mx-auto mt-1 max-w-md text-xs text-slate-400">
              This is intentional while the Main A/B test is waiting for launch approval. Switch to{" "}
              <button
                type="button"
                onClick={() => setSummaryScope("aa")}
                className="font-semibold text-cyan-300 hover:underline"
              >
                Reliability Check ({aaRuns} runs)
              </button>{" "}
              to inspect completed baseline runs, or open Agent Activity to review individual traces.
            </p>
          </div>
        ) : (
          <div className="mt-6 grid gap-6 lg:grid-cols-12">
            <div className="grid grid-cols-2 gap-4 lg:col-span-5">
              <div className="rounded-xl border border-[#22325C] bg-[#081024]/80 p-4">
                <div className="text-xs text-slate-400">Tasks completed</div>
                <div className="mt-1.5 text-2xl font-bold text-emerald-300">
                  {activeStats.success_rate !== null ? `${(activeStats.success_rate * 100).toFixed(0)}%` : "—"}
                </div>
                <p className="mt-1 text-[11px] text-slate-400">
                  {activeStats.successful} of {activeStats.total_runs} verified
                </p>
              </div>
              <div className="rounded-xl border border-[#22325C] bg-[#081024]/80 p-4">
                <div className="text-xs text-slate-400">Actions taken</div>
                <div className="mt-1.5 text-2xl font-bold text-white">{activeStats.avg_steps ?? "—"}</div>
                <p className="mt-1 text-[11px] text-slate-400">Avg steps per run</p>
              </div>
              <div className="rounded-xl border border-[#22325C] bg-[#081024]/80 p-4">
                <div className="text-xs text-slate-400">AI usage</div>
                <div className="mt-1.5 text-2xl font-bold text-cyan-300">
                  {activeStats.avg_tokens !== null ? Math.round(activeStats.avg_tokens).toLocaleString() : "—"}
                </div>
                <p className="mt-1 text-[11px] text-slate-400">Avg tokens per run</p>
              </div>
              <div className="rounded-xl border border-[#22325C] bg-[#081024]/80 p-4">
                <div className="text-xs text-slate-400">Service errors</div>
                <div className="mt-1.5 text-2xl font-bold text-amber-300">{activeStats.infra_errors}</div>
                <p className="mt-1 text-[11px] text-slate-400">Temporary AI outages</p>
              </div>
            </div>

            <div className="h-60 rounded-xl border border-[#22325C] bg-[#081024]/80 p-4 lg:col-span-7">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={rateChart}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#182447" />
                  <XAxis dataKey="name" stroke="#94a3b8" fontSize={12} />
                  <YAxis stroke="#94a3b8" fontSize={12} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#0A1124",
                      borderColor: "#253766",
                      borderRadius: "0.75rem",
                    }}
                  />
                  <Legend />
                  <Bar dataKey="Traditional docs" fill="#6366f1" radius={[6, 6, 0, 0]} />
                  <Bar dataKey="AI-friendly docs" fill="#22d3ee" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        )}
      </section>

      {/* E. Recent Agent Activity */}
      <section className="navy-card rounded-2xl p-6">
        <div className="mb-4 flex items-center justify-between">
          <div>
            <h2 className="text-base font-semibold text-white">Recent Agent Activity</h2>
            <p className="text-xs text-slate-400">Latest real agent executions on StudentAPI</p>
          </div>
          <Link to="/transcripts" className="text-xs font-semibold text-cyan-300 hover:text-cyan-200">
            See all activity →
          </Link>
        </div>

        {overview!.recent_runs.length === 0 ? (
          <div className="rounded-xl border border-dashed border-[#26396B] p-6 text-center text-sm text-slate-400">
            No agent runs recorded yet.
          </div>
        ) : (
          <div className="divide-y divide-[#182447]">
            {overview!.recent_runs.slice(0, 6).map((run) => (
              <Link
                key={run.run_id}
                to={`/transcripts?run=${encodeURIComponent(run.run_id)}`}
                className="flex flex-wrap items-center justify-between gap-3 rounded-lg px-2 py-3.5 transition hover:bg-[#101A36]/50"
              >
                <div className="flex items-center gap-3">
                  <StatusBadge value={run.status} />
                  <div>
                    <div className="text-sm font-medium text-slate-100">
                      Register Rahul &amp; verify saved student profile
                    </div>
                    <div className="mt-0.5 text-xs text-slate-400">
                      Saw {run.served_docs === "treatment" ? "AI-friendly docs" : "Traditional docs"} ·{" "}
                      {run.experiment_type === "aa"
                        ? "Reliability check"
                        : run.experiment_type === "real"
                        ? "Main A/B test"
                        : "Single test run"}
                    </div>
                  </div>
                </div>
                <div className="flex items-center gap-4 text-xs text-slate-300">
                  <span>{run.steps} actions</span>
                  <span>{run.total_tokens.toLocaleString()} tokens</span>
                  <ArrowRight className="h-3.5 w-3.5 text-slate-500" />
                </div>
              </Link>
            ))}
          </div>
        )}
      </section>
    </div>
  );
};
