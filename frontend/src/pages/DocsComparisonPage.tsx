import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ChevronDown, ChevronUp, ExternalLink, FileCode2, FileText, Info, Scale } from "lucide-react";

import { api } from "../api";
import type { DocsComparisonResponse } from "../types";

const SimpleMarkdownView: React.FC<{ markdown: string }> = ({ markdown }) => {
  const lines = markdown.split("\n");
  const blocks: React.ReactNode[] = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];
    if (line.startsWith("```")) {
      const lang = line.slice(3).trim();
      const codeLines: string[] = [];
      i++;
      while (i < lines.length && !lines[i].startsWith("```")) {
        codeLines.push(lines[i]);
        i++;
      }
      blocks.push(
        <div key={`code-${i}`} className="my-3 overflow-hidden rounded-xl border border-[#243561] bg-[#081024]">
          {lang && (
            <div className="border-b border-[#182447] px-3 py-1 text-[10px] font-semibold uppercase text-cyan-300">
              {lang}
            </div>
          )}
          <pre className="overflow-x-auto p-3 font-mono text-xs text-slate-200">{codeLines.join("\n")}</pre>
        </div>
      );
      i++;
      continue;
    }

    if (line.startsWith("|")) {
      const tableLines: string[] = [];
      while (i < lines.length && lines[i].startsWith("|")) {
        tableLines.push(lines[i]);
        i++;
      }
      const rows = tableLines
        .filter((r) => !/^\|[\s-|]+\|$/.test(r.trim()))
        .map((r) => r.split("|").slice(1, -1).map((c) => c.trim()));
      if (rows.length > 0) {
        const [head, ...body] = rows;
        blocks.push(
          <div key={`tbl-${i}`} className="my-3 overflow-x-auto">
            <table className="w-full border-collapse text-left text-xs">
              <thead>
                <tr className="bg-[#0C1733] text-slate-200">
                  {head.map((cell, ci) => (
                    <th key={ci} className="border border-[#22325C] px-2.5 py-1.5 font-semibold">
                      {cell}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {body.map((row, ri) => (
                  <tr key={ri}>
                    {row.map((cell, ci) => (
                      <td key={ci} className="border border-[#1A274A] px-2.5 py-1.5 text-slate-300">
                        {cell}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        );
      }
      continue;
    }

    if (line.startsWith("# ")) {
      blocks.push(<h1 key={`h1-${i}`} className="mb-2 text-lg font-bold text-white">{line.slice(2)}</h1>);
    } else if (line.startsWith("## ")) {
      blocks.push(<h2 key={`h2-${i}`} className="mt-5 mb-2 border-b border-[#182447] pb-1 text-base font-bold text-cyan-300">{line.slice(3)}</h2>);
    } else if (line.startsWith("### ")) {
      blocks.push(<h3 key={`h3-${i}`} className="mt-3 mb-1 text-sm font-semibold text-slate-200">{line.slice(4)}</h3>);
    } else if (line.trim() === "---") {
      blocks.push(<hr key={`hr-${i}`} className="my-4 border-[#182447]" />);
    } else if (line.trim().startsWith("- ") || /^\d+\.\s/.test(line.trim())) {
      blocks.push(<div key={`li-${i}`} className="ml-3 text-xs leading-relaxed text-slate-300">{line}</div>);
    } else if (line.trim()) {
      blocks.push(<p key={`p-${i}`} className="my-1.5 text-xs leading-relaxed text-slate-300">{line}</p>);
    }
    i++;
  }

  return <div className="space-y-0.5">{blocks}</div>;
};

export const DocsComparisonPage: React.FC = () => {
  const [docs, setDocs] = useState<DocsComparisonResponse | null>(null);
  const [viewMode, setViewMode] = useState<"rendered" | "raw">("rendered");
  const [showLlmsRaw, setShowLlmsRaw] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .getDocsComparison()
      .then(setDocs)
      .catch((err) => setError(err instanceof Error ? err.message : "Could not load documentation"))
      .finally(() => setLoading(false));
  }, []);

  if (loading) {
    return <div className="flex h-64 items-center justify-center text-sm text-slate-400">Loading documentation comparison…</div>;
  }

  if (error || !docs) {
    return (
      <div className="navy-card rounded-2xl p-6 text-sm text-rose-200">
        {error || "Could not load documentation files."}
      </div>
    );
  }

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-white">Documentation Comparison</h1>
          <p className="mt-1 text-sm text-slate-400">
            Both formats describe the exact same API—nothing is omitted or sabotaged. Only structure and AI readability differ.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <a
            href="/api/docs/raw/llms.txt"
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1.5 rounded-xl border border-cyan-400/30 bg-cyan-500/10 px-3.5 py-2 text-xs font-semibold text-cyan-200 hover:bg-cyan-500/20"
          >
            View llms.txt <ExternalLink className="h-3.5 w-3.5" />
          </a>
          <div className="inline-flex rounded-xl border border-[#22325C] bg-[#081024] p-1 text-xs">
            <button
              type="button"
              onClick={() => setViewMode("rendered")}
              className={`rounded-lg px-3 py-1.5 font-medium ${
                viewMode === "rendered" ? "bg-indigo-600 text-white" : "text-slate-400 hover:text-white"
              }`}
            >
              Preview
            </button>
            <button
              type="button"
              onClick={() => setViewMode("raw")}
              className={`rounded-lg px-3 py-1.5 font-medium ${
                viewMode === "raw" ? "bg-indigo-600 text-white" : "text-slate-400 hover:text-white"
              }`}
            >
              Source
            </button>
          </div>
        </div>
      </div>

      {/* Built-in Docs Scope Notice & Next Step */}
      <div className="navy-card flex flex-wrap items-center justify-between gap-4 rounded-2xl p-4 text-xs">
        <div className="flex items-start gap-3 max-w-3xl text-slate-300">
          <Info className="mt-0.5 h-4 w-4 shrink-0 text-cyan-300" />
          <div className="leading-relaxed">
            <strong className="text-white">Built-in study materials (custom upload not supported in UI):</strong>{" "}
            These documents power the StudentAPI benchmark. To customize documentation for a repository experiment, edit{" "}
            <code className="text-indigo-300">docs/control/index.html</code> and{" "}
            <code className="text-cyan-300">docs/treatment/index.md</code> (plus <code className="text-cyan-300">llms.txt</code>) on disk.
          </div>
        </div>
        <Link
          to="/experiments"
          className="shrink-0 rounded-xl bg-indigo-600 px-3.5 py-2 font-semibold text-white hover:bg-indigo-500"
        >
          Next: Go to Experiments →
        </Link>
      </div>

      {/* Plain-English Differences */}
      <section className="navy-card rounded-2xl p-5">
        <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-cyan-300">
          <Scale className="h-4 w-4" />
          Why We Are Testing These Two Formats
        </div>
        <div className="mt-4 grid gap-4 md:grid-cols-2">
          <div className="rounded-xl border border-indigo-400/25 bg-[#081024]/80 p-4">
            <div className="flex items-center gap-2 font-semibold text-indigo-200">
              <FileCode2 className="h-4 w-4" />
              Traditional documentation
            </div>
            <p className="mt-1.5 text-xs leading-relaxed text-slate-300">
              Classic HTML reference tables with terse field definitions and status codes. Accurate, but contains no copy-paste requests, no example payloads, and no troubleshooting tips.
            </p>
          </div>
          <div className="rounded-xl border border-cyan-400/25 bg-[#081024]/80 p-4">
            <div className="flex items-center gap-2 font-semibold text-cyan-200">
              <FileText className="h-4 w-4" />
              AI-friendly documentation
            </div>
            <p className="mt-1.5 text-xs leading-relaxed text-slate-300">
              Starts with a clean <code className="text-cyan-300">llms.txt</code> directory map, then delivers structured Markdown with exact copy-paste headers/JSON, expected responses, error fixes, and a guided workflow.
            </p>
          </div>
        </div>

        <div className="mt-4">
          <button
            type="button"
            onClick={() => setShowLlmsRaw((v) => !v)}
            className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-400 hover:text-cyan-300"
          >
            {showLlmsRaw ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
            {showLlmsRaw ? "Hide llms.txt navigation index" : "Inspect llms.txt navigation index"}
          </button>
          {showLlmsRaw && (
            <pre className="mt-2 overflow-x-auto rounded-xl border border-[#1E2D52] bg-[#070D1D] p-3 font-mono text-xs text-slate-300">
              {docs.llms_txt}
            </pre>
          )}
        </div>
      </section>

      {/* Side-by-side */}
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="navy-card flex flex-col rounded-2xl">
          <div className="flex items-center justify-between border-b border-[#182447] px-5 py-3.5">
            <span className="text-sm font-semibold text-white">Traditional Documentation (HTML)</span>
            <a
              href="/api/docs/raw/control.html"
              target="_blank"
              rel="noreferrer"
              className="text-xs text-indigo-300 hover:underline"
            >
              Open raw file
            </a>
          </div>
          <div className="p-4">
            {viewMode === "rendered" ? (
              <iframe
                title="Traditional HTML Documentation"
                srcDoc={docs.control_html}
                sandbox=""
                className="h-[560px] w-full rounded-xl border border-[#22325C] bg-white"
              />
            ) : (
              <pre className="h-[560px] overflow-auto rounded-xl bg-[#070D1D] p-4 font-mono text-xs text-slate-300">
                {docs.control_html}
              </pre>
            )}
          </div>
        </div>

        <div className="navy-card flex flex-col rounded-2xl">
          <div className="flex items-center justify-between border-b border-[#182447] px-5 py-3.5">
            <span className="text-sm font-semibold text-white">AI-Friendly Documentation (Markdown)</span>
            <a
              href="/api/docs/raw/index.md"
              target="_blank"
              rel="noreferrer"
              className="text-xs text-cyan-300 hover:underline"
            >
              Open raw file
            </a>
          </div>
          <div className="p-4">
            {viewMode === "rendered" ? (
              <div className="h-[560px] overflow-auto rounded-xl border border-[#22325C] bg-[#081024] p-4">
                <SimpleMarkdownView markdown={docs.treatment_md} />
              </div>
            ) : (
              <pre className="h-[560px] overflow-auto whitespace-pre-wrap rounded-xl bg-[#070D1D] p-4 font-mono text-xs text-slate-200">
                {docs.treatment_md}
              </pre>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
