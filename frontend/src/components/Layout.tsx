import React, { useState } from "react";
import { NavLink } from "react-router-dom";
import {
  Activity,
  BarChart3,
  BookOpen,
  FlaskConical,
  Home,
  Menu,
  Settings,
  Sparkles,
  X,
} from "lucide-react";

interface LayoutProps {
  children: React.ReactNode;
  mockMode?: boolean;
}

const NAV_ITEMS = [
  { to: "/", label: "Home", icon: Home },
  { to: "/experiments", label: "Experiments", icon: FlaskConical },
  { to: "/transcripts", label: "Agent Activity", icon: Activity },
  { to: "/results", label: "Results", icon: BarChart3 },
  { to: "/docs", label: "Documentation", icon: BookOpen },
  { to: "/settings", label: "Settings", icon: Settings },
];

export const Layout: React.FC<LayoutProps> = ({ children, mockMode }) => {
  const [mobileOpen, setMobileOpen] = useState(false);

  const navContent = (
    <div className="flex h-full flex-col justify-between p-5">
      <div>
        <div className="mb-8 flex items-center gap-3 px-2">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500/30 to-cyan-500/20 text-cyan-300 ring-1 ring-cyan-400/30">
            <Sparkles className="h-5 w-5" />
          </div>
          <div>
            <div className="text-base font-semibold tracking-tight text-white">DocsLab</div>
            <div className="text-xs text-slate-400">AI Docs Experiment Studio</div>
          </div>
        </div>

        <nav className="space-y-1.5">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === "/"}
              onClick={() => setMobileOpen(false)}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-xl px-3.5 py-2.5 text-sm font-medium transition ${
                  isActive
                    ? "bg-gradient-to-r from-indigo-600/25 to-cyan-500/10 text-white ring-1 ring-indigo-400/40 shadow-sm"
                    : "text-slate-400 hover:bg-[#111C3B]/70 hover:text-slate-100"
                }`
              }
            >
              <Icon className="h-4 w-4 shrink-0 text-cyan-300/80" />
              {label}
            </NavLink>
          ))}
        </nav>
      </div>

      <div className="space-y-3">
        {mockMode && (
          <div className="rounded-xl border border-fuchsia-400/30 bg-fuchsia-500/10 p-3 text-xs text-fuchsia-200">
            <div className="font-semibold">Smoke Test Mode Active</div>
            <p className="mt-0.5 text-fuchsia-300/80">
              Simulated runs are excluded from experiment metrics and charts.
            </p>
          </div>
        )}
        <div className="rounded-xl border border-[#22325C] bg-[#0B142C]/80 p-3.5 text-xs text-slate-400">
          <div className="font-medium text-slate-200">Live Controlled Study</div>
          <p className="mt-1 leading-relaxed text-slate-400">
            Comparing Traditional HTML docs against AI-friendly Markdown + llms.txt on real agent tasks.
          </p>
        </div>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen text-slate-100">
      {/* Desktop sidebar */}
      <aside className="hidden w-64 shrink-0 border-r border-[#182447] bg-[#080F22]/90 backdrop-blur lg:block">
        <div className="sticky top-0 h-screen">{navContent}</div>
      </aside>

      {/* Mobile drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="fixed inset-0 bg-black/75 backdrop-blur-sm" onClick={() => setMobileOpen(false)} />
          <aside className="relative z-10 w-64 border-r border-[#182447] bg-[#080F22]">
            <button
              type="button"
              onClick={() => setMobileOpen(false)}
              className="absolute right-3 top-4 rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white"
              aria-label="Close navigation"
            >
              <X className="h-5 w-5" />
            </button>
            {navContent}
          </aside>
        </div>
      )}

      {/* Main content */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center justify-between border-b border-[#182447] bg-[#080F22]/80 px-4 py-3 backdrop-blur lg:hidden">
          <div className="flex items-center gap-2.5 font-semibold text-white">
            <Sparkles className="h-5 w-5 text-cyan-300" />
            DocsLab
          </div>
          <button
            type="button"
            onClick={() => setMobileOpen(true)}
            className="rounded-lg border border-[#243561] p-1.5 text-slate-300 hover:bg-[#111C3B]"
            aria-label="Open navigation"
          >
            <Menu className="h-5 w-5" />
          </button>
        </header>
        <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6 sm:px-6 lg:px-10 lg:py-8">
          {children}
        </main>
      </div>
    </div>
  );
};
