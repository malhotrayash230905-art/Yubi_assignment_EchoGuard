import React from "react";
import { NavLink, useLocation, useNavigate } from "react-router-dom";
import {
  Activity,
  BrainCircuit,
  ClipboardCheck,
  FileSearch,
  FlaskConical,
  LayoutDashboard,
  Menu,
  ShieldCheck,
  SlidersHorizontal,
  Swords,
  Upload,
  X,
} from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/input";
import { cn } from "@/lib/utils";
import type { AuditRunSummary, HealthResponse } from "@/types/api";

interface AppShellProps {
  children: React.ReactNode;
  runs: AuditRunSummary[];
  selectedRunId: string;
  onSelectRunId: (runId: string) => void;
  health: HealthResponse | null;
}

const NAV_SECTIONS = [
  {
    heading: "Monitoring",
    items: [
      { to: "/", label: "Overview", icon: LayoutDashboard, end: true },
      { to: "/investigations", label: "Call Investigations", icon: FileSearch, end: false },
      { to: "/intelligence", label: "Cross-Call Intelligence", icon: BrainCircuit, end: false },
    ],
  },
  {
    heading: "Safety & Governance",
    items: [
      { to: "/playground", label: "Policy Playground", icon: FlaskConical, end: false },
      { to: "/redteam", label: "Red-Team Simulator", icon: Swords, end: false },
    ],
  },
  {
    heading: "Investigation",
    items: [
      { to: "/incidents", label: "Incident Management", icon: ClipboardCheck, end: false },
    ],
  },
  {
    heading: "System",
    items: [
      { to: "/policies", label: "Upload & Benchmarks", icon: SlidersHorizontal, end: false },
    ],
  },
];

export function AppShell({
  children,
  runs,
  selectedRunId,
  onSelectRunId,
  health,
}: AppShellProps) {
  const [mobileOpen, setMobileOpen] = React.useState(false);
  const location = useLocation();
  const navigate = useNavigate();

  const pageTitle = React.useMemo(() => {
    if (location.pathname === "/") return "Assurance Overview";
    if (location.pathname.startsWith("/investigations")) return "Call Investigations";
    if (location.pathname.startsWith("/intelligence")) return "Cross-Call Intelligence";
    if (location.pathname.startsWith("/playground")) return "Policy Playground & Versioning";
    if (location.pathname.startsWith("/redteam")) return "Adversarial Red-Team Simulator";
    if (location.pathname.startsWith("/incidents")) return "Human Review & Incident Management";
    if (location.pathname.startsWith("/calls/")) return "Call Audit & Replay";
    if (location.pathname.startsWith("/policies")) return "Upload, Policies & Performance";
    return "EchoGuard Console";
  }, [location.pathname]);

  const activeRun = runs.find((r) => r.run_id === selectedRunId) ?? null;

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 flex">
      {/* Mobile Overlay */}
      {mobileOpen && (
        <div
          className="fixed inset-0 z-40 bg-slate-900/40 backdrop-blur-xs lg:hidden"
          onClick={() => setMobileOpen(false)}
        />
      )}

      {/* Sidebar */}
      <aside
        className={cn(
          "fixed inset-y-0 left-0 z-50 flex w-64 flex-col border-r border-slate-200 bg-white transition-transform duration-200 lg:static lg:translate-x-0",
          mobileOpen ? "translate-x-0" : "-translate-x-full"
        )}
      >
        <div className="flex h-16 items-center justify-between border-b border-slate-100 px-5">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-slate-900 text-white shadow-xs">
              <ShieldCheck className="h-5 w-5 text-blue-400" />
            </div>
            <div>
              <div className="text-sm font-bold tracking-tight text-slate-900">
                EchoGuard
              </div>
              <div className="text-[11px] font-medium text-slate-500">
                Voice Safety Console
              </div>
            </div>
          </div>
          <button
            type="button"
            className="rounded-md p-1 text-slate-500 hover:bg-slate-100 lg:hidden"
            onClick={() => setMobileOpen(false)}
            aria-label="Close navigation"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <nav className="flex-1 space-y-4 overflow-y-auto px-3 py-4">
          {NAV_SECTIONS.map((section) => (
            <div key={section.heading} className="space-y-1">
              <div className="px-3 pb-1 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                {section.heading}
              </div>
              {section.items.map((item) => {
                const Icon = item.icon;
                return (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    end={item.end}
                    onClick={() => setMobileOpen(false)}
                    className={({ isActive }) =>
                      cn(
                        "flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-all duration-150",
                        isActive
                          ? "bg-blue-50/90 text-blue-700 shadow-[inset_3px_0_0_0_#2563EB]"
                          : "text-slate-600 hover:bg-slate-100/80 hover:text-slate-900"
                      )
                    }
                  >
                    <Icon className="h-4 w-4 shrink-0" />
                    <span>{item.label}</span>
                  </NavLink>
                );
              })}
            </div>
          ))}
        </nav>

        <div className="border-t border-slate-100 p-4 space-y-3">
          <div className="rounded-lg border border-slate-200/80 bg-slate-50/80 p-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold text-slate-700">Engine Status</span>
              <span className="inline-flex items-center gap-1.5 text-[11px] font-medium text-emerald-700">
                <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
                {health?.database_connected ? "Healthy" : "Connecting"}
              </span>
            </div>
            <div className="mt-2 space-y-1 text-[11px] text-slate-500">
              <div className="flex justify-between">
                <span>Persistence</span>
                <span className="font-mono text-slate-700">
                  SQLite ({health?.wal_mode?.toUpperCase() ?? "WAL"})
                </span>
              </div>
              <div className="flex justify-between">
                <span>Active Policies</span>
                <span className="font-mono text-slate-700">
                  {health?.registered_rules ?? 6} Deterministic
                </span>
              </div>
            </div>
          </div>
          <div className="text-[11px] leading-relaxed text-slate-400">
            Transcript & tool-event auditor. No external LLM keys required.
          </div>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-16 items-center justify-between gap-4 border-b border-slate-200/80 bg-white/95 px-4 backdrop-blur-xs sm:px-6">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              className="rounded-lg border border-slate-200 p-2 text-slate-600 hover:bg-slate-50 lg:hidden"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation"
            >
              <Menu className="h-4 w-4" />
            </button>
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <h1 className="truncate text-base font-semibold text-slate-900 sm:text-lg">
                  {pageTitle}
                </h1>
                {activeRun && (
                  <Badge variant={activeRun.source_type === "upload" ? "primary" : "neutral"}>
                    {activeRun.source_type === "sample" ? "Synthetic Sample" : "Uploaded Batch"}
                  </Badge>
                )}
              </div>
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            <div className="hidden items-center gap-2 sm:flex">
              <Activity className="h-3.5 w-3.5 text-slate-400" />
              <Select
                aria-label="Filter by audit run"
                value={selectedRunId}
                onChange={(e) => onSelectRunId(e.target.value)}
                className="h-8 max-w-[230px] text-xs"
              >
                <option value="">All Audit Runs ({runs.length})</option>
                {runs.map((run) => (
                  <option key={run.run_id} value={run.run_id}>
                    {run.filename} ({run.source_type === "sample" ? "Sample" : "Upload"} ·{" "}
                    {run.total_calls} calls)
                  </option>
                ))}
              </Select>
            </div>

            <Button
              variant="primary"
              size="sm"
              onClick={() => navigate("/policies")}
            >
              <Upload className="h-3.5 w-3.5" />
              <span>Upload JSONL</span>
            </Button>
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-6">
          <div key={location.pathname} className="mx-auto max-w-7xl page-transition">
            {children}
          </div>
        </main>
      </div>
    </div>
  );
}
