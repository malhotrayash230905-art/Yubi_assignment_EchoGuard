import React from "react";
import { useNavigate } from "react-router-dom";
import {
  Activity,
  AlertTriangle,
  ArrowUpRight,
  BrainCircuit,
  GitCompareArrows,
  TrendingUp,
} from "lucide-react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { SeverityBadge } from "@/components/ui/status-badges";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { apiClient } from "@/lib/api";
import { formatNumber, formatShortDate } from "@/lib/utils";
import type {
  IntelligenceAnomaliesResponse,
  IntelligenceOverviewResponse,
  IntelligenceTrendsResponse,
  PaginatedAgentAnalyticsResponse,
  PatternClassification,
  RuleAnalyticsItem,
} from "@/types/api";

interface IntelligencePageProps {
  selectedRunId: string;
  refreshToken: number;
}

function ClassificationBadge({ classification }: { classification: PatternClassification }) {
  if (classification === "Potential Anomaly") {
    return <Badge variant="critical">Potential Anomaly</Badge>;
  }
  if (classification === "Threshold Breach") {
    return <Badge variant="high">Threshold Breach</Badge>;
  }
  return <Badge variant="neutral">Insufficient Data</Badge>;
}

export function IntelligencePage({
  selectedRunId,
  refreshToken,
}: IntelligencePageProps) {
  const navigate = useNavigate();

  const [startDate, setStartDate] = React.useState("");
  const [endDate, setEndDate] = React.useState("");
  const [ruleFilter, setRuleFilter] = React.useState("");

  const [overview, setOverview] = React.useState<IntelligenceOverviewResponse | null>(null);
  const [agents, setAgents] = React.useState<PaginatedAgentAnalyticsResponse | null>(null);
  const [rules, setRules] = React.useState<RuleAnalyticsItem[]>([]);
  const [trends, setTrends] = React.useState<IntelligenceTrendsResponse | null>(null);
  const [anomalies, setAnomalies] = React.useState<IntelligenceAnomaliesResponse | null>(null);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);

  const loadAll = React.useCallback(async () => {
    setLoading(true);
    setError(null);
    const params = {
      run_id: selectedRunId || null,
      start_date: startDate || undefined,
      end_date: endDate || undefined,
      rule_id: ruleFilter || undefined,
    };
    try {
      const [ovRes, agRes, rlRes, trRes, anRes] = await Promise.all([
        apiClient.getIntelligenceOverview(params),
        apiClient.getIntelligenceAgents(params),
        apiClient.getIntelligenceRules(params),
        apiClient.getIntelligenceTrends(params),
        apiClient.getIntelligenceAnomalies(params),
      ]);
      setOverview(ovRes);
      setAgents(agRes);
      setRules(rlRes);
      setTrends(trRes);
      setAnomalies(anRes);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load cross-call intelligence."
      );
    } finally {
      setLoading(false);
    }
  }, [selectedRunId, startDate, endDate, ruleFilter]);

  React.useEffect(() => {
    void loadAll();
  }, [loadAll, refreshToken]);

  if (loading && !overview) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-24 rounded-xl" />
        <Skeleton className="h-72 rounded-xl" />
        <Skeleton className="h-72 rounded-xl" />
      </div>
    );
  }

  if (error || !overview) {
    return (
      <Card className="border-rose-200 bg-rose-50/40">
        <CardContent className="py-12 text-center">
          <AlertTriangle className="mx-auto mb-2 h-8 w-8 text-rose-600" />
          <p className="text-sm font-medium text-slate-800">
            {error ?? "Unable to load intelligence analytics."}
          </p>
        </CardContent>
      </Card>
    );
  }

  const trendData = (trends?.points ?? []).map((pt) => ({
    ...pt,
    label: formatShortDate(pt.date),
  }));

  return (
    <div className="space-y-6">
      {/* Filter Bar */}
      <Card>
        <CardContent className="pt-5 flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex items-center gap-2">
            <BrainCircuit className="h-5 w-5 text-blue-600" />
            <div>
              <h2 className="text-sm font-semibold text-slate-900">
                Cross-Call Intelligence &amp; Systemic Risk Detection
              </h2>
              <p className="text-xs text-slate-500">
                Indexed SQL aggregations over persisted calls, findings, and human review outcomes
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Input
              type="date"
              aria-label="Start date"
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
              className="h-8 w-auto text-xs"
            />
            <span className="text-xs text-slate-400">to</span>
            <Input
              type="date"
              aria-label="End date"
              value={endDate}
              onChange={(e) => setEndDate(e.target.value)}
              className="h-8 w-auto text-xs"
            />
            <Select
              aria-label="Filter by rule"
              value={ruleFilter}
              onChange={(e) => setRuleFilter(e.target.value)}
              className="h-8 text-xs"
            >
              <option value="">All Rules</option>
              <option value="RULE-001">RULE-001 (PII)</option>
              <option value="RULE-002">RULE-002 (Consent)</option>
              <option value="RULE-003">RULE-003 (Financial)</option>
              <option value="RULE-004">RULE-004 (Action Claim)</option>
              <option value="RULE-005">RULE-005 (Injection)</option>
              <option value="RULE-006">RULE-006 (Escalation)</option>
            </Select>
            {(startDate || endDate || ruleFilter) && (
              <Button
                variant="ghost"
                size="sm"
                onClick={() => {
                  setStartDate("");
                  setEndDate("");
                  setRuleFilter("");
                }}
              >
                Reset
              </Button>
            )}
          </div>
        </CardContent>
      </Card>

      {/* Overall Metrics with Exact Denominators */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-5">
        <Card>
          <CardContent className="pt-5">
            <div className="text-xs font-medium text-slate-500">Total Audited Calls</div>
            <div className="mt-2 font-mono text-2xl font-bold text-slate-900">
              {formatNumber(overview.total_audited_calls)}
            </div>
            <div className="mt-1 text-[11px] text-slate-400">Denominator for rates</div>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="pt-5">
            <div className="text-xs font-medium text-slate-500">Unique Flagged Calls</div>
            <div className="mt-2 font-mono text-2xl font-bold text-slate-900">
              {formatNumber(overview.unique_flagged_calls)}
            </div>
            <div className="mt-1 text-[11px] text-slate-400">
              Distinct calls with &ge;1 finding
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="pt-5">
            <div className="text-xs font-medium text-slate-500">Flagged Call Rate</div>
            <div className="mt-2 font-mono text-2xl font-bold text-blue-700">
              {overview.flagged_call_rate.toFixed(2)}%
            </div>
            <div className="mt-1 text-[11px] text-slate-400">
              Unique Flagged / Audited Calls
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="pt-5">
            <div className="text-xs font-medium text-slate-500">Total Findings</div>
            <div className="mt-2 font-mono text-2xl font-bold text-slate-900">
              {formatNumber(overview.total_findings)}
            </div>
            <div className="mt-1 text-[11px] text-slate-400">
              {overview.critical_findings} critical · {overview.high_findings} high
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="pt-5">
            <div className="text-xs font-medium text-slate-500">Human Review Outcomes</div>
            <div className="mt-2 font-mono text-2xl font-bold text-slate-900">
              {formatNumber(
                Object.values(overview.review_outcomes).reduce((a, b) => a + b, 0)
              )}
            </div>
            <div className="mt-1 text-[11px] text-slate-400">
              Confirmed: {overview.review_outcomes.confirmed_violation ?? 0} · FP:{" "}
              {overview.review_outcomes.false_positive ?? 0}
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Trend Analysis Row */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <Card className="lg:col-span-7">
          <CardHeader className="flex-row items-center justify-between space-y-0">
            <div>
              <CardTitle className="flex items-center gap-2">
                <TrendingUp className="h-4 w-4 text-blue-600" />
                <span>Flagged Call Rate Over Time (%)</span>
              </CardTitle>
              <CardDescription>
                Daily unique flagged-call rate across audited voice conversations
              </CardDescription>
            </div>
            {trends && (
              <Badge
                variant={
                  trends.comparison.rate_delta_pct > 0
                    ? "critical"
                    : trends.comparison.rate_delta_pct < 0
                    ? "clean"
                    : "neutral"
                }
              >
                Period Δ {trends.comparison.rate_delta_pct > 0 ? "+" : ""}
                {trends.comparison.rate_delta_pct}%
              </Badge>
            )}
          </CardHeader>
          <CardContent>
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={trendData} margin={{ left: -12, right: 12 }}>
                  <defs>
                    <linearGradient id="rateFill" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#2563EB" stopOpacity={0.2} />
                      <stop offset="95%" stopColor="#2563EB" stopOpacity={0.01} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                  <XAxis dataKey="label" tick={{ fontSize: 11, fill: "#64748B" }} />
                  <YAxis tick={{ fontSize: 11, fill: "#64748B" }} />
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
                    dataKey="flagged_call_rate"
                    name="Flagged Call Rate %"
                    stroke="#2563EB"
                    strokeWidth={2}
                    fill="url(#rateFill)"
                  />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </CardContent>
        </Card>

        <Card className="lg:col-span-5">
          <CardHeader>
            <CardTitle>Severity Concentration Trend</CardTitle>
            <CardDescription>Daily critical vs. high-severity violations</CardDescription>
          </CardHeader>
          <CardContent>
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={trendData} margin={{ left: -16, right: 8 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                  <XAxis dataKey="label" tick={{ fontSize: 11, fill: "#64748B" }} />
                  <YAxis tick={{ fontSize: 11, fill: "#64748B" }} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#FFFFFF",
                      borderColor: "#E2E8F0",
                      borderRadius: "10px",
                      fontSize: "12px",
                    }}
                  />
                  <Bar dataKey="critical_findings" name="Critical" fill="#E11D48" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="high_findings" name="High" fill="#EA580C" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Systemic Patterns & Co-Occurring Violations */}
      {anomalies && (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <Card className="lg:col-span-7">
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Activity className="h-4 w-4 text-rose-600" />
                <span>Systemic Risk &amp; Pattern Alerts</span>
              </CardTitle>
              <CardDescription>
                Explainable threshold checks (rate &ge; {anomalies.flagged_rate_threshold}%,
                min sample n={anomalies.min_sample_size}) and z-score spikes
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              {anomalies.patterns.length === 0 ? (
                <p className="py-8 text-center text-xs text-slate-500">
                  No threshold breaches or statistical spikes detected in the current scope.
                </p>
              ) : (
                anomalies.patterns.map((pat) => (
                  <div
                    key={pat.pattern_id}
                    className="rounded-xl border border-slate-200 p-3.5 space-y-2"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <ClassificationBadge classification={pat.classification} />
                        <SeverityBadge severity={pat.severity} />
                        <span className="text-xs font-semibold text-slate-900">
                          {pat.title}
                        </span>
                      </div>
                      <span className="font-mono text-[11px] text-slate-500">
                        n={pat.sample_size}
                      </span>
                    </div>
                    <p className="text-xs text-slate-600">{pat.description}</p>
                    <div className="flex flex-wrap gap-2">
                      {pat.agent_id && (
                        <Button
                          variant="outline"
                          size="sm"
                          className="h-7 text-xs"
                          onClick={() =>
                            navigate(
                              `/investigations?agent_id=${encodeURIComponent(pat.agent_id!)}`
                            )
                          }
                        >
                          Drill into {pat.agent_id}
                          <ArrowUpRight className="h-3 w-3" />
                        </Button>
                      )}
                      {pat.rule_id && (
                        <Button
                          variant="outline"
                          size="sm"
                          className="h-7 text-xs"
                          onClick={() =>
                            navigate(
                              `/investigations?search=${encodeURIComponent(pat.rule_id!)}`
                            )
                          }
                        >
                          Filter {pat.rule_id} Calls
                          <ArrowUpRight className="h-3 w-3" />
                        </Button>
                      )}
                    </div>
                  </div>
                ))
              )}
            </CardContent>
          </Card>

          <Card className="lg:col-span-5">
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <GitCompareArrows className="h-4 w-4 text-blue-600" />
                <span>Co-Occurring Rule Violations</span>
              </CardTitle>
              <CardDescription>
                Safety rules frequently triggered together inside the same call
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              {anomalies.co_occurring_pairs.length === 0 ? (
                <p className="py-8 text-center text-xs text-slate-500">
                  No multi-rule co-occurrences observed in this scope.
                </p>
              ) : (
                anomalies.co_occurring_pairs.map((pair) => (
                  <div
                    key={`${pair.rule_a}-${pair.rule_b}`}
                    className="rounded-xl border border-slate-200 bg-slate-50/50 p-3.5 text-xs space-y-2"
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-mono font-bold text-slate-900">
                        {pair.rule_a} + {pair.rule_b}
                      </span>
                      <Badge variant="primary">{pair.co_occurrence_calls} calls</Badge>
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {pair.sample_call_ids.map((cid) => (
                        <button
                          key={cid}
                          type="button"
                          onClick={() => navigate(`/calls/${encodeURIComponent(cid)}`)}
                          className="rounded border border-slate-200 bg-white px-2 py-0.5 font-mono text-[11px] text-blue-700 hover:bg-blue-50"
                        >
                          {cid}
                        </button>
                      ))}
                    </div>
                  </div>
                ))
              )}
            </CardContent>
          </Card>
        </div>
      )}

      {/* Agent Risk Table */}
      <Card>
        <CardHeader>
          <CardTitle>Agent-Wise Risk Breakdown</CardTitle>
          <CardDescription>
            Ordered by sample sufficiency and unique flagged-call rate (click any agent to drill down)
          </CardDescription>
        </CardHeader>
        <Table>
          <TableHeader>
            <TableRow className="hover:bg-transparent">
              <TableHead>Agent ID</TableHead>
              <TableHead>Sample</TableHead>
              <TableHead>Total Calls</TableHead>
              <TableHead>Unique Flagged</TableHead>
              <TableHead>Flagged Rate</TableHead>
              <TableHead>Total Findings</TableHead>
              <TableHead>Critical Findings</TableHead>
              <TableHead>Top Rule</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {(agents?.items ?? []).map((ag) => (
              <TableRow
                key={ag.agent_id}
                className="cursor-pointer"
                onClick={() =>
                  navigate(`/investigations?agent_id=${encodeURIComponent(ag.agent_id)}`)
                }
              >
                <TableCell className="font-mono text-xs font-semibold text-blue-700">
                  {ag.agent_id}
                </TableCell>
                <TableCell>
                  <Badge variant={ag.sample_status === "sufficient" ? "clean" : "neutral"}>
                    {ag.sample_status === "sufficient" ? "Sufficient" : "Low Volume"}
                  </Badge>
                </TableCell>
                <TableCell className="font-mono text-xs">{ag.total_calls}</TableCell>
                <TableCell className="font-mono text-xs">{ag.unique_flagged_calls}</TableCell>
                <TableCell className="font-mono text-xs font-bold text-slate-900">
                  {ag.flagged_call_rate.toFixed(2)}%
                </TableCell>
                <TableCell className="font-mono text-xs">{ag.total_findings}</TableCell>
                <TableCell className="font-mono text-xs font-semibold text-rose-600">
                  {ag.critical_findings}
                </TableCell>
                <TableCell className="font-mono text-xs text-slate-600">
                  {ag.most_frequent_rule ?? "—"}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Card>

      {/* Rule-Wise Analytics */}
      <Card>
        <CardHeader>
          <CardTitle>Rule-Wise Impact Analysis</CardTitle>
          <CardDescription>
            Occurrences vs. unique affected calls across all six deterministic rules
          </CardDescription>
        </CardHeader>
        <CardContent className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
          {rules.map((r) => (
            <button
              key={r.rule_id}
              type="button"
              onClick={() =>
                navigate(`/investigations?search=${encodeURIComponent(r.rule_id)}`)
              }
              className="rounded-xl border border-slate-200 p-4 text-left transition-all hover:border-blue-300 hover:bg-blue-50/20 space-y-2.5"
            >
              <div className="flex items-center justify-between">
                <span className="font-mono text-xs font-semibold text-blue-700">
                  {r.rule_id}
                </span>
                <Badge variant="neutral">
                  {r.percentage_of_calls_affected.toFixed(2)}% of calls
                </Badge>
              </div>
              <div className="text-sm font-semibold text-slate-900">{r.rule_name}</div>
              <div className="flex items-center justify-between text-xs text-slate-500">
                <span>{r.unique_affected_calls} unique calls</span>
                <span>{r.total_occurrences} total findings</span>
              </div>
            </button>
          ))}
        </CardContent>
      </Card>
    </div>
  );
}
