import React, { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ChevronDown, ChevronUp, Play, RefreshCw, ShieldCheck } from "lucide-react";

import { api } from "../api";
import { StatusBadge } from "../components/StatusBadge";
import type { ExperimentBatch, ExperimentDescriptor, ExperimentsResponse } from "../types";

export const ExperimentsPage: React.FC = () => {
  const [data, setData] = useState<ExperimentsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [modalExp, setModalExp] = useState<ExperimentDescriptor | null>(null);
  const [runCount, setRunCount] = useState(10);
  const [starting, setStarting] = useState(false);
  const [startError, setStartError] = useState<string | null>(null);
  const [activeBatch, setActiveBatch] = useState<ExperimentBatch | null>(null);
  const [expandedTech, setExpandedTech] = useState<Record<string, boolean>>({});

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.getExperiments();
      setData(res);
      const running = res.batches.find((b) => b.status === "running");
      if (running) setActiveBatch(running);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load experiments");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (!activeBatch || activeBatch.status !== "running") return;
    const timer = window.setInterval(async () => {
      try {
        const res = await api.getBatchProgress(activeBatch.batch_id);
        setActiveBatch(res.batch);
        if (res.batch.status !== "running") {
          void load();
        }
      } catch {
        // ignore transient poll failure
      }
    }, 2000);
    return () => window.clearInterval(timer);
  }, [activeBatch, load]);

  const handleStart = async () => {
    if (!modalExp) return;
    setStarting(true);
    setStartError(null);
    try {
      const res = await api.startExperiment(modalExp.type, runCount);
      setActiveBatch(res.batch);
      setModalExp(null);
      void load();
    } catch (err) {
      setStartError(err instanceof Error ? err.message : "Could not start batch");
    } finally {
      setStarting(false);
    }
  };

  if (loading && !data) {
    return <div className="flex h-64 items-center justify-center text-sm text-slate-400">Loading experiments…</div>;
  }

  if (error && !data) {
    return (
      <div className="navy-card rounded-2xl p-6 text-rose-200">
        <div className="font-semibold">Unable to load experiments</div>
        <p className="mt-1 text-sm text-rose-300/80">{error}</p>
      </div>
    );
  }

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-white">Experiments</h1>
          <p className="mt-1 text-sm text-slate-400">
            Run fairness checks and compare how different documentation formats affect AI agent performance.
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

      {/* Researcher Workflow & Required Inputs Guidance */}
      <div className="navy-card rounded-2xl p-5">
        <div className="text-xs font-semibold uppercase tracking-wider text-cyan-300">
          How to Run an Experiment (Built-In StudentAPI Benchmark)
        </div>
        <div className="mt-3 grid gap-3 sm:grid-cols-3 text-xs leading-relaxed text-slate-300">
          <div className="rounded-xl border border-[#1E2D52] bg-[#081024]/75 p-3.5">
            <div className="font-semibold text-white">1. Fixed benchmark task</div>
            <p className="mt-1 text-slate-400">
              Both experiments test the built-in StudentAPI student-registration task. No document upload or custom task entry is required or supported here.
            </p>
          </div>
          <div className="rounded-xl border border-[#1E2D52] bg-[#081024]/75 p-3.5">
            <div className="font-semibold text-white">2. What you provide</div>
            <p className="mt-1 text-slate-400">
              Once API credentials are set in <code className="text-cyan-300">.env</code> and the experiment is approved to run, your only input is the <strong>number of runs</strong> to launch.
            </p>
          </div>
          <div className="rounded-xl border border-[#1E2D52] bg-[#081024]/75 p-3.5">
            <div className="font-semibold text-white">3. What to do next</div>
            <p className="mt-1 text-slate-400">
              Run the Reliability Check first to verify fair 50/50 splitting, then approve and launch the Main A/B Study (recommended: 50+ runs per group).
            </p>
          </div>
        </div>
      </div>

      {activeBatch && (
        <div className="navy-card rounded-2xl border-cyan-400/30 p-5">
          <div className="flex items-center justify-between gap-2 text-sm">
            <span className="font-semibold text-white">
              {activeBatch.experiment_type === "aa"
                ? "Running Reliability Check Batch"
                : "Running Main A/B Experiment Batch"}
            </span>
            <StatusBadge value={activeBatch.status} />
          </div>
          <div className="mt-3 flex items-center gap-3">
            <div className="h-2.5 flex-1 overflow-hidden rounded-full bg-[#081024]">
              <div
                className="h-full rounded-full bg-gradient-to-r from-indigo-500 to-cyan-400 transition-all"
                style={{
                  width: `${Math.min(
                    100,
                    Math.round((activeBatch.completed_runs / Math.max(1, activeBatch.requested_runs)) * 100)
                  )}%`,
                }}
              />
            </div>
            <span className="text-xs font-semibold text-cyan-300">
              {activeBatch.completed_runs} of {activeBatch.requested_runs} runs finished
            </span>
          </div>
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        {data!.experiments.map((exp) => {
          const isAA = exp.type === "aa";
          const title = isAA ? "System Reliability Check (A/A Test)" : "Documentation Impact Study (A/B Test)";
          const purpose = isAA
            ? "Confirms that random group assignment and performance tracking work cleanly when both groups receive the exact same traditional documentation."
            : "Tests whether AI-friendly Markdown + llms.txt helps AI agents complete tasks more often, in fewer actions, and with lower AI usage than traditional HTML docs.";
          const displayStatus = isAA && exp.run_count >= 20 ? "completed" : exp.status;
          const techOpen = Boolean(expandedTech[exp.type]);

          return (
            <div key={exp.type} className="navy-card flex flex-col justify-between rounded-2xl p-6">
              <div>
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <div className="text-xs font-semibold uppercase tracking-wider text-cyan-300">
                      {isAA ? "Step 1 · Fairness & Sanity Check" : "Step 2 · Main Comparison"}
                    </div>
                    <h2 className="mt-1 text-xl font-bold text-white">{title}</h2>
                  </div>
                  <StatusBadge value={displayStatus} />
                </div>

                <p className="mt-3 text-sm leading-relaxed text-slate-300">{purpose}</p>

                <div className="mt-5 space-y-2.5">
                  <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                    What the two groups receive (50 / 50 split)
                  </div>
                  <div className="grid gap-2 sm:grid-cols-2">
                    <div className="rounded-xl border border-[#22325C] bg-[#081024]/80 p-3 text-xs">
                      <div className="font-semibold text-indigo-300">Group A (50%)</div>
                      <div className="mt-1 text-slate-300">Traditional HTML reference documentation</div>
                    </div>
                    <div className="rounded-xl border border-[#22325C] bg-[#081024]/80 p-3 text-xs">
                      <div className="font-semibold text-cyan-300">Group B (50%)</div>
                      <div className="mt-1 text-slate-300">
                        {isAA
                          ? "Traditional HTML reference documentation (same as Group A)"
                          : "AI-friendly Markdown + llms.txt with examples & error fixes"}
                      </div>
                    </div>
                  </div>
                </div>

                <div className="mt-5 rounded-xl border border-[#22325C] bg-[#081024]/60 p-3.5 text-xs">
                  <div className="font-semibold text-slate-300">What we measure</div>
                  <div className="mt-1.5 flex flex-wrap gap-2 text-slate-300">
                    <span className="rounded-md bg-[#111C3B] px-2.5 py-1">Tasks completed</span>
                    <span className="rounded-md bg-[#111C3B] px-2.5 py-1">Actions taken</span>
                    <span className="rounded-md bg-[#111C3B] px-2.5 py-1">AI usage</span>
                  </div>
                </div>

                {/* Expandable Technical Details */}
                <div className="mt-4">
                  <button
                    type="button"
                    onClick={() => setExpandedTech((prev) => ({ ...prev, [exp.type]: !prev[exp.type] }))}
                    className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-400 hover:text-slate-200"
                  >
                    {techOpen ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
                    {techOpen ? "Hide technical details" : "Show technical details"}
                  </button>
                  {techOpen && (
                    <div className="mt-2 rounded-xl border border-[#1E2D52] bg-[#070D1D] p-3 font-mono text-[11px] text-slate-400 space-y-1">
                      <div>Experiment: {exp.name}</div>
                      <div>Flagsmith flag: {exp.flag_name}</div>
                      <div>Flagsmith experiment ID: {exp.flagsmith_experiment_id || "—"}</div>
                      <div>Flagsmith status: {exp.status}</div>
                    </div>
                  )}
                </div>
              </div>

              <div className="mt-6 flex flex-wrap items-center justify-between gap-3 border-t border-[#182447] pt-4">
                <div className="text-xs text-slate-400">
                  <strong className="text-slate-200">{exp.run_count}</strong> real runs recorded
                </div>
                <div className="flex items-center gap-2">
                  <Link
                    to="/results"
                    className="rounded-xl border border-[#243561] px-3.5 py-2 text-xs font-medium text-slate-300 hover:bg-[#111C3B]"
                  >
                    View Results
                  </Link>
                  <button
                    type="button"
                    onClick={() => {
                      setRunCount(isAA ? 10 : 20);
                      setStartError(null);
                      setModalExp(exp);
                    }}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-indigo-600 to-cyan-600 px-4 py-2 text-xs font-semibold text-white shadow-sm hover:from-indigo-500 hover:to-cyan-500"
                  >
                    <Play className="h-3.5 w-3.5" />
                    {!isAA && exp.status !== "running" && !data?.mock_llm
                      ? "Prepare Launch"
                      : "Run Agent Batch"}
                  </button>
                </div>
              </div>
            </div>
          );
        })}
      </div>

      {/* Guided Launch Modal */}
      {modalExp && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
          <div className="navy-card w-full max-w-md rounded-2xl p-6 shadow-2xl">
            <h3 className="text-lg font-bold text-white">
              {modalExp.type === "aa"
                ? "Run Reliability Check Batch"
                : "Documentation Impact Study"}
            </h3>
            <p className="mt-1.5 text-xs leading-relaxed text-slate-300">
              {modalExp.type === "real" && modalExp.status !== "running" && !data?.mock_llm
                ? "This main experiment is currently in Preparing mode to protect your results until you explicitly approve starting it."
                : "Choose how many AI agent tasks to run. Each agent will be assigned a documentation version at random and verified automatically."}
            </p>

            {modalExp.type === "real" && modalExp.status !== "running" && !data?.mock_llm ? (
              <div className="mt-4 rounded-xl border border-amber-400/30 bg-amber-500/10 p-4 text-xs text-amber-100">
                <div className="flex items-center gap-2 font-semibold">
                  <ShieldCheck className="h-4 w-4 text-amber-300" />
                  Launch Approval Gate Active
                </div>
                <p className="mt-1.5 leading-relaxed text-amber-200/80">
                  The real A/B experiment has not been started yet so zero test traffic mixes into your final comparison. Confirm approval in chat when you are ready to launch.
                </p>
              </div>
            ) : (
              <div className="mt-4 space-y-3">
                <label className="block text-xs font-medium text-slate-300" htmlFor="guided-run-count">
                  Step 1 · Number of AI agent runs (1 to {data?.max_runs})
                </label>
                <input
                  id="guided-run-count"
                  type="number"
                  min={1}
                  max={data?.max_runs}
                  value={runCount}
                  onChange={(e) => setRunCount(Math.max(1, Number(e.target.value)))}
                  className="w-full rounded-xl border border-[#243561] bg-[#081024] px-3.5 py-2.5 text-sm text-white focus:border-cyan-400 focus:outline-none"
                />
                <div className="rounded-xl border border-[#22325C] bg-[#081024]/70 p-3 text-xs text-slate-400">
                  Step 2 · Every agent gets the identical task: register Rahul and verify the saved record.
                </div>
              </div>
            )}

            {startError && (
              <div className="mt-3 rounded-xl border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-200">
                {startError}
              </div>
            )}

            <div className="mt-6 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setModalExp(null)}
                className="rounded-xl border border-[#243561] px-4 py-2 text-xs font-medium text-slate-300 hover:bg-[#111C3B]"
              >
                Close
              </button>
              {(modalExp.type === "aa" || modalExp.status === "running" || data?.mock_llm) && (
                <button
                  type="button"
                  disabled={starting}
                  onClick={() => void handleStart()}
                  className="rounded-xl bg-gradient-to-r from-indigo-600 to-cyan-600 px-4 py-2 text-xs font-semibold text-white hover:from-indigo-500 hover:to-cyan-500 disabled:opacity-50"
                >
                  {starting ? "Starting…" : `Start ${runCount} Runs`}
                </button>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
