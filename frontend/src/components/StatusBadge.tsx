import React from "react";

const LABELS: Record<string, string> = {
  success: "Completed",
  failed: "Did not complete",
  infra_error: "Service error",
  running: "Running",
  completed: "Completed",
  created: "Preparing",
  control: "Traditional docs",
  treatment: "AI-friendly docs",
  mock: "Smoke test",
};

const STYLES: Record<string, string> = {
  success: "bg-emerald-500/15 text-emerald-300 border-emerald-400/30",
  failed: "bg-rose-500/15 text-rose-300 border-rose-400/30",
  infra_error: "bg-amber-500/15 text-amber-300 border-amber-400/30",
  running: "bg-sky-500/15 text-sky-300 border-sky-400/30",
  completed: "bg-emerald-500/15 text-emerald-300 border-emerald-400/30",
  created: "bg-slate-700/40 text-slate-300 border-slate-500/30",
  control: "bg-indigo-500/15 text-indigo-200 border-indigo-400/30",
  treatment: "bg-cyan-500/15 text-cyan-200 border-cyan-400/30",
  mock: "bg-fuchsia-500/15 text-fuchsia-300 border-fuchsia-400/30",
};

export const StatusBadge: React.FC<{
  value: string | null | undefined;
  labelOverride?: string;
}> = ({ value, labelOverride }) => {
  const key = (value || "unknown").toLowerCase();
  const cls = STYLES[key] || "bg-slate-800/80 text-slate-300 border-slate-700";
  const text = labelOverride ?? LABELS[key] ?? value ?? "—";
  return (
    <span className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium tracking-tight ${cls}`}>
      {text}
    </span>
  );
};
