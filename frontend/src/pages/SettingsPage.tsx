import React, { useEffect, useState } from "react";
import { CheckCircle2, XCircle } from "lucide-react";

import { api } from "../api";
import type { SettingsResponse } from "../types";

const StatusPill: React.FC<{ ok: boolean; yes?: string; no?: string }> = ({
  ok,
  yes = "Connected",
  no = "Not configured",
}) => (
  <span
    className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-medium ${
      ok
        ? "border-emerald-400/30 bg-emerald-500/15 text-emerald-300"
        : "border-amber-400/30 bg-amber-500/15 text-amber-200"
    }`}
  >
    {ok ? <CheckCircle2 className="h-3 w-3" /> : <XCircle className="h-3 w-3" />}
    {ok ? yes : no}
  </span>
);

export const SettingsPage: React.FC = () => {
  const [settings, setSettings] = useState<SettingsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .getSettings()
      .then(setSettings)
      .catch((err) => setError(err instanceof Error ? err.message : "Could not load settings"))
      .finally(() => setLoading(false));
  }, []);

  if (loading) {
    return <div className="flex h-64 items-center justify-center text-sm text-slate-400">Loading settings…</div>;
  }

  if (error || !settings) {
    return (
      <div className="navy-card rounded-2xl p-6 text-sm text-rose-200">
        {error || "Could not load settings."}
      </div>
    );
  }

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-white">Settings</h1>
        <p className="mt-1 text-sm text-slate-400">
          System configuration and connection status. API keys remain secured on the server and are never exposed here.
        </p>
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="navy-card rounded-2xl p-6 space-y-4">
          <h2 className="text-sm font-semibold text-white">Connected Services</h2>
          <div className="space-y-3 text-xs">
            <div className="flex items-center justify-between">
              <span className="text-slate-400">Google Gemini AI</span>
              <StatusPill ok={settings.llm.has_gemini_api_key} />
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-400">Flagsmith Experiment SDK</span>
              <StatusPill ok={settings.flagsmith.has_environment_key} />
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-400">Flagsmith Results Proxy</span>
              <StatusPill ok={settings.flagsmith.has_admin_api_key} />
            </div>
            <div className="flex items-center justify-between border-t border-[#182447] pt-3">
              <span className="text-slate-400">Flagsmith Project</span>
              <span className="font-mono text-slate-200">{settings.flagsmith.project_id || "—"}</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-400">Environment Reference</span>
              <span className="font-mono text-slate-300">{settings.flagsmith.environment_key_masked || "—"}</span>
            </div>
          </div>
        </div>

        <div className="navy-card rounded-2xl p-6 space-y-4">
          <h2 className="text-sm font-semibold text-white">AI Agent Configuration</h2>
          <div className="space-y-3 text-xs">
            <div className="flex items-center justify-between">
              <span className="text-slate-400">Active AI Model</span>
              <span className="font-mono font-semibold text-cyan-300">{settings.llm.model}</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-400">Temperature</span>
              <span className="font-mono text-slate-200">{settings.llm.temperature}</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-400">Max Actions per Run</span>
              <span className="font-mono text-slate-200">{settings.llm.max_agent_steps}</span>
            </div>
            <div className="flex items-center justify-between border-t border-[#182447] pt-3">
              <span className="text-slate-400">Run Mode</span>
              <StatusPill
                ok={!settings.llm.mock_llm}
                yes="Live AI Agents"
                no="Smoke Mode Only"
              />
            </div>
          </div>
        </div>

        <div className="navy-card rounded-2xl p-6 space-y-4">
          <h2 className="text-sm font-semibold text-white">Experiment Limits &amp; Storage</h2>
          <div className="space-y-3 text-xs">
            <div className="flex items-center justify-between">
              <span className="text-slate-400">Max Runs per Launch</span>
              <span className="font-mono text-slate-200">{settings.runner.max_runs}</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-400">Parallel Workers</span>
              <span className="font-mono text-slate-200">{settings.runner.max_concurrency}</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-400">A/A Flag / Exp ID</span>
              <span className="font-mono text-slate-300">
                {settings.flagsmith.aa_flag_name} / {settings.flagsmith.aa_experiment_id || "—"}
              </span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-400">Real Flag / Exp ID</span>
              <span className="font-mono text-slate-300">
                {settings.flagsmith.real_flag_name} / {settings.flagsmith.real_experiment_id || "—"}
              </span>
            </div>
            <div className="border-t border-[#182447] pt-3">
              <span className="text-slate-400">Local Database</span>
              <div className="mt-1 break-all font-mono text-[11px] text-slate-300">
                {settings.runner.database_path}
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
