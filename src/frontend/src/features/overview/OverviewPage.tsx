import React from "react";
import { useNavigate } from "react-router-dom";
import {
  AlertOctagon,
  ArrowRight,
  Clock,
  PhoneCall,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { SeverityBadge } from "@/components/ui/status-badges";
import { apiClient } from "@/lib/api";
import { formatDateTime, formatNumber, formatShortDate } from "@/lib/utils";
import type { DashboardSummaryResponse, Severity } from "@/types/api";

interface OverviewPageProps {
  selectedRunId: string;
  refreshToken: number;
}

const SEVERITY_COLORS: Record<Severity, string> = {
  critical: "#E11D48",
  high: "#EA580C",
  medium: "#D97706",
  low: "#0284C7",
};

export function OverviewPage({ selectedRunId, refreshToken }: OverviewPageProps) {
  const [summary, setSummary] = React.useState<DashboardSummaryResponse | null>(null);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);
  const navigate = useNavigate();

  const loadSummary = React.useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await apiClient.getDashboardSummary(selectedRunId || null);
      setSummary(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load dashboard summary.");
    } finally {
      setLoading(false);
    }
  }, [selectedRunId]);

  React.useEffect(() => {
    void loadSummary();
  }, [loadSummary, refreshToken]);

  if (loading) {
    return (
      <div className="space-y-6">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-5">
          {Array.from({ length: 5 }).map((_, idx) => (
            <Skeleton key={idx} className="h-28 rounded-xl" />
          ))}
        </div>
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <Skeleton className="h-80 rounded-xl lg:col-span-7" />
          <Skeleton className="h-80 rounded-xl lg:col-span-5" />
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <Card className="border-rose-200 bg-rose-50/50">
        <CardContent className="flex flex-col items-center justify-center py-12 text-center">
          <AlertOctagon className="h-8 w-8 text-rose-600 mb-3" />
          <h2 className="text-base font-semibold text-slate-900">Unable to load metrics</h2>
          <p className="mt-1 text-sm text-slate-600">{error}</p>
          <Button variant="outline" size="sm" className="mt-4" onClick={() => void loadSummary()}>
            <RefreshCw className="h-3.5 w-3.5" />
            Retry
          </Button>
        </CardContent>
      </Card>
    );
  }

  if (!summary || summary.total_calls === 0) {
    return (
      <Card>
        <CardContent className="flex flex-col items-center justify-center py-16 text-center">
          <ShieldCheck className="h-10 w-10 text-blue-600 mb-3" />
          <h2 className="text-base font-semibold text-slate-900">No audited calls yet</h2>
          <p className="mt-1 max-w-md text-sm text-slate-500">
            Upload a JSONL voice-agent transcript batch or run the bundled synthetic sample
            dataset from Policy &amp; Performance to view safety analytics.
          </p>
          <Button variant="primary" className="mt-5" onClick={() => navigate("/policies")}>
            Go to Upload &amp; Policies
          </Button>
        </CardContent>
      </Card>
    );
  }

  const totalFindings = summary.severity_distribution.reduce((acc, s) => acc + s.count, 0);
  const maxRuleCount = Math.max(1, ...summary.top_triggered_rules.map((r) => r.count));
  const trendData = summary.safety_trend.map((pt) => ({
    ...pt,
    label: formatShortDate(pt.date),
  }));

  return (
    <div className="space-y-6">
      {/* KPI Strip */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-5">
        <Card>
          <CardContent className="pt-5">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-slate-500">Total Calls Audited</span>
              <div className="rounded-lg bg-blue-50 p-2 text-blue-600">
                <PhoneCall className="h-4 w-4" />
              </div>
            </div>
            <div className="mt-2 text-2xl font-bold tracking-tight text-slate-900">
              {formatNumber(summary.total_calls)}
            </div>
            <div className="mt-1 text-xs text-slate-500">
              {formatNumber(summary.clean_calls)} clean · {formatNumber(summary.error_calls)} errors
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="pt-5">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-slate-500">Flagged Calls</span>
              <div className="rounded-lg bg-amber-50 p-2 text-amber-600">
                <ShieldAlert className="h-4 w-4" />
              </div>
            </div>
            <div className="mt-2 text-2xl font-bold tracking-tight text-slate-900">
              {formatNumber(summary.flagged_calls)}
            </div>
            <div className="mt-1 text-xs text-slate-500">
              Across {Object.keys(summary.source_breakdown).length || 1} source batch(es)
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="pt-5">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-slate-500">Critical Violations</span>
              <div className="rounded-lg bg-rose-50 p-2 text-rose-600">
                <AlertOctagon className="h-4 w-4" />
              </div>
            </div>
            <div className="mt-2 text-2xl font-bold tracking-tight text-rose-600">
              {formatNumber(summary.critical_violations)}
            </div>
            <div className="mt-1 text-xs text-slate-500">
              Never classified as clean
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="pt-5">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-slate-500">Flagged Percentage</span>
              <div className="rounded-lg bg-slate-100 p-2 text-slate-700">
                <ShieldCheck className="h-4 w-4" />
              </div>
            </div>
            <div className="mt-2 text-2xl font-bold tracking-tight text-slate-900">
              {summary.flagged_percentage.toFixed(2)}%
            </div>
            <div className="mt-1 text-xs text-slate-500">
              Clean rate {(100 - summary.flagged_percentage).toFixed(2)}%
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="pt-5">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-slate-500">Avg Audit Latency</span>
              <div className="rounded-lg bg-emerald-50 p-2 text-emerald-600">
                <Clock className="h-4 w-4" />
              </div>
            </div>
            <div className="mt-2 text-2xl font-bold tracking-tight text-slate-900">
              {summary.avg_processing_latency_ms.toFixed(2)} ms
            </div>
            <div className="mt-1 text-xs text-slate-500">
              Deterministic per-call eval
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Charts Row */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <Card className="lg:col-span-7">
          <CardHeader className="flex-row items-center justify-between space-y-0">
            <div>
              <CardTitle>Safety &amp; Violation Trend</CardTitle>
              <CardDescription>Daily call volume vs. flagged safety breaches</CardDescription>
            </div>
          </CardHeader>
          <CardContent>
            <div className="h-72 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={trendData} margin={{ top: 10, right: 12, left: -16, bottom: 0 }}>
                  <defs>
                    <linearGradient id="cleanFill" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#2563EB" stopOpacity={0.18} />
                      <stop offset="95%" stopColor="#2563EB" stopOpacity={0.01} />
                    </linearGradient>
                    <linearGradient id="flaggedFill" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#E11D48" stopOpacity={0.2} />
                      <stop offset="95%" stopColor="#E11D48" stopOpacity={0.01} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                  <XAxis
                    dataKey="label"
                    tick={{ fontSize: 11, fill: "#64748B" }}
                    axisLine={false}
                    tickLine={false}
                  />
                  <YAxis
                    tick={{ fontSize: 11, fill: "#64748B" }}
                    axisLine={false}
                    tickLine={false}
                  />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#FFFFFF",
                      borderColor: "#E2E8F0",
                      borderRadius: "10px",
                      fontSize: "12px",
                    }}
                  />
                  <Area
                    type="monotone"
                    dataKey="total_calls"
                    name="Total Calls"
                    stroke="#2563EB"
                    strokeWidth={2}
                    fillOpacity={1}
                    fill="url(#cleanFill)"
                  />
                  <Area
                    type="monotone"
                    dataKey="flagged_calls"
                    name="Flagged Calls"
                    stroke="#E11D48"
                    strokeWidth={2}
                    fillOpacity={1}
                    fill="url(#flaggedFill)"
                  />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </CardContent>
        </Card>

        <Card className="lg:col-span-5">
          <CardHeader>
            <CardTitle>Severity Distribution</CardTitle>
            <CardDescription>
              {formatNumber(totalFindings)} total policy findings by risk tier
            </CardDescription>
          </CardHeader>
          <CardContent>
            <div className="flex flex-col items-center sm:flex-row sm:items-center gap-4">
              <div className="h-56 w-56 shrink-0">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={summary.severity_distribution}
                      dataKey="count"
                      nameKey="severity"
                      innerRadius={58}
                      outerRadius={84}
                      paddingAngle={3}
                    >
                      {summary.severity_distribution.map((entry) => (
                        <Cell
                          key={entry.severity}
                          fill={SEVERITY_COLORS[entry.severity]}
                        />
                      ))}
                    </Pie>
                    <Tooltip
                      contentStyle={{
                        backgroundColor: "#FFFFFF",
                        borderColor: "#E2E8F0",
                        borderRadius: "10px",
                        fontSize: "12px",
                      }}
                    />
                  </PieChart>
                </ResponsiveContainer>
              </div>
              <div className="w-full flex-1 space-y-2.5">
                {summary.severity_distribution.map((item) => {
                  const pct = totalFindings > 0 ? (item.count / totalFindings) * 100 : 0;
                  return (
                    <button
                      key={item.severity}
                      type="button"
                      onClick={() => navigate(`/investigations?severity=${item.severity}`)}
                      className="flex w-full items-center justify-between rounded-lg border border-slate-100 px-3 py-2 text-left text-xs transition-colors hover:bg-slate-50"
                    >
                      <div className="flex items-center gap-2">
                        <span
                          className="h-2.5 w-2.5 rounded-full"
                          style={{ backgroundColor: SEVERITY_COLORS[item.severity] }}
                        />
                        <span className="capitalize font-medium text-slate-700">
                          {item.severity}
                        </span>
                      </div>
                      <div className="font-mono text-slate-600">
                        {item.count}{" "}
                        <span className="text-slate-400">({pct.toFixed(0)}%)</span>
                      </div>
                    </button>
                  );
                })}
              </div>
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Bottom Row */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <Card className="lg:col-span-5">
          <CardHeader>
            <CardTitle>Most Frequently Triggered Rules</CardTitle>
            <CardDescription>Click any rule severity to inspect matching calls</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {summary.top_triggered_rules.length === 0 ? (
              <p className="py-8 text-center text-sm text-slate-500">
                No rule violations recorded in this scope.
              </p>
            ) : (
              summary.top_triggered_rules.map((rule) => {
                const widthPct = Math.round((rule.count / maxRuleCount) * 100);
                return (
                  <div key={rule.rule_id} className="space-y-1.5">
                    <div className="flex items-center justify-between gap-2 text-xs">
                      <div className="flex items-center gap-2 min-w-0">
                        <span className="font-mono text-[11px] font-semibold text-slate-500">
                          {rule.rule_id}
                        </span>
                        <span className="truncate font-medium text-slate-800">
                          {rule.rule_name}
                        </span>
                      </div>
                      <div className="flex items-center gap-2 shrink-0">
                        <SeverityBadge severity={rule.severity} />
                        <span className="w-7 text-right font-mono font-semibold text-slate-700">
                          {rule.count}
                        </span>
                      </div>
                    </div>
                    <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100">
                      <div
                        className="h-full rounded-full transition-all duration-300"
                        style={{
                          width: `${widthPct}%`,
                          backgroundColor: SEVERITY_COLORS[rule.severity],
                        }}
                      />
                    </div>
                  </div>
                );
              })
            )}
          </CardContent>
        </Card>

        <Card className="lg:col-span-7">
          <CardHeader className="flex-row items-center justify-between space-y-0">
            <div>
              <CardTitle>Recent Critical &amp; High Incidents</CardTitle>
              <CardDescription>
                Redacted evidence-backed alerts ordered by risk score
              </CardDescription>
            </div>
            <Button
              variant="ghost"
              size="sm"
              onClick={() => navigate("/investigations?audit_status=flagged")}
            >
              View all
              <ArrowRight className="h-3.5 w-3.5" />
            </Button>
          </CardHeader>
          <CardContent className="space-y-2.5">
            {summary.recent_critical_incidents.length === 0 ? (
              <p className="py-8 text-center text-sm text-slate-500">
                No critical or high-severity incidents detected.
              </p>
            ) : (
              summary.recent_critical_incidents.map((inc) => (
                <button
                  key={`${inc.run_id}-${inc.call_id}`}
                  type="button"
                  onClick={() =>
                    navigate(
                      `/calls/${encodeURIComponent(inc.call_id)}?run_id=${encodeURIComponent(
                        inc.run_id
                      )}`
                    )
                  }
                  className="flex w-full items-start justify-between gap-4 rounded-xl border border-slate-200/80 p-3.5 text-left transition-all hover:border-blue-200 hover:bg-blue-50/30"
                >
                  <div className="min-w-0 space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-xs font-semibold text-slate-900">
                        {inc.call_id}
                      </span>
                      <SeverityBadge severity={inc.max_severity} />
                      <span className="text-xs font-medium text-slate-600">
                        {inc.top_rule_name}
                      </span>
                    </div>
                    <p className="line-clamp-1 text-xs text-slate-500">
                      {inc.top_explanation}
                    </p>
                    <div className="text-[11px] text-slate-400">
                      {inc.agent_id} · {formatDateTime(inc.started_at)}
                    </div>
                  </div>
                  <div className="shrink-0 text-right">
                    <div className="text-[11px] uppercase tracking-wider text-slate-400">
                      Risk
                    </div>
                    <div className="font-mono text-sm font-bold text-slate-900">
                      {inc.risk_score}
                    </div>
                  </div>
                </button>
              ))
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
