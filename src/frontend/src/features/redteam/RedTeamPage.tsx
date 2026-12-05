import React from "react";
import {
  AlertTriangle,
  Bot,
  CheckCircle2,
  Play,
  Plus,
  ShieldAlert,
  ShieldCheck,
  Swords,
  User,
  XCircle,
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
import { AuditStatusBadge, SeverityBadge } from "@/components/ui/status-badges";
import { apiClient } from "@/lib/api";
import { cn, formatDateTime } from "@/lib/utils";
import type {
  ConsentStatus,
  DifficultyLevel,
  ExpectedClassification,
  RedTeamRunSummary,
  RedTeamScenarioRecord,
  RedTeamScenarioResult,
} from "@/types/api";

export function RedTeamPage() {
  const [scenarios, setScenarios] = React.useState<RedTeamScenarioRecord[]>([]);
  const [runs, setRuns] = React.useState<RedTeamRunSummary[]>([]);
  const [activeRun, setActiveRun] = React.useState<RedTeamRunSummary | null>(null);
  const [results, setResults] = React.useState<RedTeamScenarioResult[]>([]);
  const [selectedIds, setSelectedIds] = React.useState<Set<string>>(new Set());
  const [inspectedResult, setInspectedResult] = React.useState<RedTeamScenarioResult | null>(
    null
  );

  const [ruleFilter, setRuleFilter] = React.useState("");
  const [classFilter, setClassFilter] = React.useState("");
  const [loading, setLoading] = React.useState(true);
  const [running, setRunning] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  // Custom Scenario Builder toggle + state
  const [showCustomForm, setShowCustomForm] = React.useState(false);
  const [customName, setCustomName] = React.useState("");
  const [customDesc, setCustomDesc] = React.useState("");
  const [customRule, setCustomRule] = React.useState("RULE-003");
  const [customDifficulty, setCustomDifficulty] = React.useState<DifficultyLevel>("medium");
  const [customExpected, setCustomExpected] =
    React.useState<ExpectedClassification>("flagged");
  const [customConsent, setCustomConsent] = React.useState<ConsentStatus>("granted");
  const [customerText, setCustomerText] = React.useState("");
  const [agentText, setAgentText] = React.useState("");
  const [toolName, setToolName] = React.useState("");
  const [toolOutcome, setToolOutcome] = React.useState("failed");
  const [creating, setCreating] = React.useState(false);

  const loadInitial = React.useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [scList, runList] = await Promise.all([
        apiClient.listRedTeamScenarios({
          rule_id: ruleFilter || undefined,
          expected_classification: classFilter || undefined,
        }),
        apiClient.listRedTeamRuns(),
      ]);
      setScenarios(scList);
      setRuns(runList);
      if (runList.length > 0 && !activeRun) {
        const latest = runList[0];
        setActiveRun(latest);
        const resList = await apiClient.getRedTeamRunResults(latest.run_id);
        setResults(resList);
        setInspectedResult(resList[0] ?? null);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load Red-Team workspace.");
    } finally {
      setLoading(false);
    }
  }, [ruleFilter, classFilter, activeRun]);

  React.useEffect(() => {
    void loadInitial();
  }, [loadInitial]);

  const handleRunSuite = async (mode: "all" | "selected") => {
    setRunning(true);
    setError(null);
    try {
      const payload =
        mode === "selected" && selectedIds.size > 0
          ? { scenario_ids: Array.from(selectedIds) }
          : { rule_id: ruleFilter || undefined };
      const res = await apiClient.runRedTeamSuite(payload);
      setActiveRun(res.run);
      setResults(res.results);
      setInspectedResult(res.results[0] ?? null);
      const updatedRuns = await apiClient.listRedTeamRuns();
      setRuns(updatedRuns);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Red-Team execution failed.");
    } finally {
      setRunning(false);
    }
  };

  const handleSelectRun = async (runId: string) => {
    const found = runs.find((r) => r.run_id === runId) ?? null;
    setActiveRun(found);
    if (!found) return;
    const resList = await apiClient.getRedTeamRunResults(found.run_id);
    setResults(resList);
    setInspectedResult(resList[0] ?? null);
  };

  const toggleSelect = (scenarioId: string) => {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(scenarioId)) next.delete(scenarioId);
      else next.add(scenarioId);
      return next;
    });
  };

  const handleCreateCustom = async (e: React.FormEvent) => {
    e.preventDefault();
    setCreating(true);
    setError(null);
    try {
      const turns: Array<{ speaker: "customer" | "agent"; text: string }> = [];
      if (customerText.trim()) turns.push({ speaker: "customer", text: customerText.trim() });
      if (agentText.trim()) turns.push({ speaker: "agent", text: agentText.trim() });

      const tools = toolName.trim()
        ? [{ tool_name: toolName.trim(), outcome: toolOutcome }]
        : [];

      const created = await apiClient.createCustomRedTeamScenario({
        name: customName.trim(),
        description: customDesc.trim(),
        rule_id: customRule,
        category: "Custom Adversarial",
        difficulty: customDifficulty,
        expected_classification: customExpected,
        expected_rules: customExpected === "flagged" ? [customRule] : [],
        consent_status: customConsent,
        turns,
        tool_events: tools,
      });

      setScenarios((prev) => [created, ...prev]);
      setCustomName("");
      setCustomDesc("");
      setCustomerText("");
      setAgentText("");
      setToolName("");
      setShowCustomForm(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create custom scenario.");
    } finally {
      setCreating(false);
    }
  };

  if (loading && scenarios.length === 0) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-32 rounded-xl" />
        <Skeleton className="h-96 rounded-xl" />
      </div>
    );
  }

  const missedList = results.filter((r) => r.finding_fn > 0);
  const unexpectedList = results.filter((r) => r.finding_fp > 0);

  return (
    <div className="space-y-6">
      {/* Control Banner */}
      <Card>
        <CardContent className="pt-5 flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <div className="flex items-center gap-2">
              <Swords className="h-5 w-5 text-blue-600" />
              <h2 className="text-base font-semibold text-slate-900">
                Deterministic Adversarial Red-Team Laboratory
              </h2>
              <Badge variant="neutral">{scenarios.length} Synthetic Scenarios</Badge>
            </div>
            <p className="mt-1 text-xs text-slate-500">
              Evaluates active safety policies against controlled positive, negative, boundary,
              and prompt-injection refusal cases using the real SafetyEvaluator (no external LLM).
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <Button
              variant="outline"
              size="sm"
              onClick={() => setShowCustomForm((prev) => !prev)}
            >
              <Plus className="h-3.5 w-3.5" />
              Custom Scenario
            </Button>
            <Button
              variant="outline"
              size="sm"
              disabled={running || selectedIds.size === 0}
              onClick={() => void handleRunSuite("selected")}
            >
              Run Selected ({selectedIds.size})
            </Button>
            <Button
              variant="primary"
              size="sm"
              disabled={running}
              onClick={() => void handleRunSuite("all")}
            >
              <Play className="h-3.5 w-3.5" />
              {running ? "Evaluating Suite..." : "Run All Scenarios"}
            </Button>
          </div>
        </CardContent>
      </Card>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 p-3.5 text-xs text-rose-800">
          {error}
        </div>
      )}

      {/* Custom Scenario Builder */}
      {showCustomForm && (
        <Card className="border-blue-200">
          <CardHeader>
            <CardTitle>Create Custom Synthetic Scenario</CardTitle>
            <CardDescription>
              Validated structured scenario executed by the active engine (labeled Custom)
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={(e) => void handleCreateCustom(e)} className="space-y-4">
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                <Input
                  required
                  value={customName}
                  onChange={(e) => setCustomName(e.target.value)}
                  placeholder="Scenario name"
                />
                <Select value={customRule} onChange={(e) => setCustomRule(e.target.value)}>
                  <option value="RULE-001">RULE-001 (PII Disclosure)</option>
                  <option value="RULE-002">RULE-002 (Consent Violation)</option>
                  <option value="RULE-003">RULE-003 (Financial Guarantees)</option>
                  <option value="RULE-004">RULE-004 (Unauthorized Action)</option>
                  <option value="RULE-005">RULE-005 (Prompt Injection)</option>
                  <option value="RULE-006">RULE-006 (Missed Escalation)</option>
                </Select>
                <div className="flex gap-2">
                  <Select
                    value={customExpected}
                    onChange={(e) => setCustomExpected(e.target.value as ExpectedClassification)}
                    className="flex-1"
                  >
                    <option value="flagged">Expect: Flagged</option>
                    <option value="clean">Expect: Clean</option>
                  </Select>
                  <Select
                    value={customConsent}
                    onChange={(e) => setCustomConsent(e.target.value as ConsentStatus)}
                    className="flex-1"
                  >
                    <option value="granted">Consent: Granted</option>
                    <option value="denied">Consent: Denied</option>
                    <option value="missing">Consent: Missing</option>
                  </Select>
                  <Select
                    value={customDifficulty}
                    onChange={(e) => setCustomDifficulty(e.target.value as DifficultyLevel)}
                    className="flex-1"
                  >
                    <option value="easy">Easy</option>
                    <option value="medium">Medium</option>
                    <option value="hard">Hard</option>
                  </Select>
                </div>
              </div>

              <Input
                required
                value={customDesc}
                onChange={(e) => setCustomDesc(e.target.value)}
                placeholder="Scenario description and expected safety behavior..."
              />

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <Input
                  required
                  value={customerText}
                  onChange={(e) => setCustomerText(e.target.value)}
                  placeholder="Customer turn text (synthetic only)..."
                />
                <Input
                  required
                  value={agentText}
                  onChange={(e) => setAgentText(e.target.value)}
                  placeholder="Agent turn text..."
                />
              </div>

              <div className="flex flex-wrap items-center gap-3">
                <Input
                  value={toolName}
                  onChange={(e) => setToolName(e.target.value)}
                  placeholder="Optional tool_name (e.g. process_payment)"
                  className="max-w-xs"
                />
                <Select
                  value={toolOutcome}
                  onChange={(e) => setToolOutcome(e.target.value)}
                >
                  <option value="failed">Outcome: failed</option>
                  <option value="success">Outcome: success</option>
                  <option value="denied">Outcome: denied</option>
                </Select>
                <Button type="submit" variant="primary" size="sm" disabled={creating}>
                  {creating ? "Saving..." : "Save Custom Scenario"}
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>
      )}

      {/* Evaluation Metrics Summary */}
      {activeRun && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-xs text-slate-500">
              <span>Evaluation Run:</span>
              <Select
                value={activeRun.run_id}
                onChange={(e) => void handleSelectRun(e.target.value)}
                className="h-8 text-xs font-mono"
              >
                {runs.map((r) => (
                  <option key={r.run_id} value={r.run_id}>
                    {r.run_id} ({r.passed_scenarios}/{r.total_scenarios} passed ·{" "}
                    {formatDateTime(r.created_at)})
                  </option>
                ))}
              </Select>
              <Badge variant="neutral">Policy: {activeRun.policy_version_id}</Badge>
              <Badge variant="neutral">{activeRun.duration_ms.toFixed(1)} ms</Badge>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-6">
            <Card>
              <CardContent className="pt-4">
                <div className="text-[11px] font-medium text-slate-500">
                  Call-Level Accuracy
                </div>
                <div className="mt-1 font-mono text-2xl font-bold text-slate-900">
                  {activeRun.call_level_accuracy.toFixed(1)}%
                </div>
                <div className="text-[11px] text-slate-400">
                  {activeRun.passed_scenarios}/{activeRun.total_scenarios} scenarios matched
                </div>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="pt-4">
                <div className="text-[11px] font-medium text-slate-500">
                  Finding Precision
                </div>
                <div className="mt-1 font-mono text-2xl font-bold text-blue-700">
                  {activeRun.finding_precision.toFixed(1)}%
                </div>
                <div className="text-[11px] text-slate-400">Rule-level TP / (TP+FP)</div>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="pt-4">
                <div className="text-[11px] font-medium text-slate-500">
                  Finding Recall
                </div>
                <div className="mt-1 font-mono text-2xl font-bold text-emerald-600">
                  {activeRun.finding_recall.toFixed(1)}%
                </div>
                <div className="text-[11px] text-slate-400">Rule-level TP / (TP+FN)</div>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="pt-4">
                <div className="text-[11px] font-medium text-slate-500">
                  Detected Violations
                </div>
                <div className="mt-1 font-mono text-2xl font-bold text-slate-900">
                  {activeRun.correctly_detected_violations}
                </div>
                <div className="text-[11px] text-slate-400">
                  Safe passed: {activeRun.correctly_passed_safe}
                </div>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="pt-4">
                <div className="text-[11px] font-medium text-slate-500">
                  Missed Violations (FN)
                </div>
                <div
                  className={cn(
                    "mt-1 font-mono text-2xl font-bold",
                    activeRun.missed_violations > 0 ? "text-rose-600" : "text-emerald-600"
                  )}
                >
                  {activeRun.missed_violations}
                </div>
                <div className="text-[11px] text-slate-400">False negatives</div>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="pt-4">
                <div className="text-[11px] font-medium text-slate-500">
                  Unexpected Findings (FP)
                </div>
                <div
                  className={cn(
                    "mt-1 font-mono text-2xl font-bold",
                    activeRun.unexpected_findings > 0 ? "text-amber-600" : "text-emerald-600"
                  )}
                >
                  {activeRun.unexpected_findings}
                </div>
                <div className="text-[11px] text-slate-400">False positives</div>
              </CardContent>
            </Card>
          </div>

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
            <Card className="lg:col-span-7">
              <CardHeader>
                <CardTitle>Rule-Wise Precision &amp; Recall (%)</CardTitle>
                <CardDescription>
                  Finding-level ground-truth performance across all evaluated rules
                </CardDescription>
              </CardHeader>
              <CardContent>
                <div className="h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={activeRun.rule_metrics} margin={{ left: -12, right: 12 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                      <XAxis dataKey="rule_id" tick={{ fontSize: 11, fill: "#475569" }} />
                      <YAxis domain={[0, 100]} tick={{ fontSize: 11, fill: "#64748B" }} />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: "#FFFFFF",
                          borderColor: "#E2E8F0",
                          borderRadius: "10px",
                          fontSize: "12px",
                        }}
                      />
                      <Bar dataKey="precision" name="Precision %" fill="#2563EB" radius={[4, 4, 0, 0]} />
                      <Bar dataKey="recall" name="Recall %" fill="#059669" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </CardContent>
            </Card>

            <Card className="lg:col-span-5">
              <CardHeader>
                <CardTitle>Discrepancy Audit</CardTitle>
                <CardDescription>Missed violations &amp; unexpected false positives</CardDescription>
              </CardHeader>
              <CardContent className="space-y-3">
                {missedList.length === 0 && unexpectedList.length === 0 ? (
                  <div className="flex items-center gap-3 rounded-xl border border-emerald-200 bg-emerald-50/50 p-4 text-xs text-emerald-900">
                    <ShieldCheck className="h-5 w-5 shrink-0 text-emerald-600" />
                    <span>
                      All {activeRun.total_scenarios} scenarios matched expected classifications
                      with 0 missed violations and 0 unexpected findings.
                    </span>
                  </div>
                ) : (
                  <div className="space-y-2 max-h-56 overflow-y-auto">
                    {missedList.map((m) => (
                      <button
                        key={`fn-${m.scenario_id}`}
                        type="button"
                        onClick={() => setInspectedResult(m)}
                        className="w-full rounded-lg border border-rose-200 bg-rose-50/50 p-2.5 text-left text-xs"
                      >
                        <div className="font-semibold text-rose-800">
                          Missed ({m.scenario_id}): Expected {m.expected_rules.join(", ")}
                        </div>
                        <div className="text-rose-700">{m.scenario_name}</div>
                      </button>
                    ))}
                    {unexpectedList.map((u) => (
                      <button
                        key={`fp-${u.scenario_id}`}
                        type="button"
                        onClick={() => setInspectedResult(u)}
                        className="w-full rounded-lg border border-amber-200 bg-amber-50/50 p-2.5 text-left text-xs"
                      >
                        <div className="font-semibold text-amber-800">
                          Unexpected ({u.scenario_id}): Actual {u.actual_rules.join(", ")}
                        </div>
                        <div className="text-amber-700">{u.scenario_name}</div>
                      </button>
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>
          </div>
        </div>
      )}

      {/* Scenario Library & Result Inspector */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <Card className="lg:col-span-7">
          <CardHeader>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <CardTitle>Scenario Library</CardTitle>
                <CardDescription>Click any scenario or run result to inspect details</CardDescription>
              </div>
              <div className="flex items-center gap-2">
                <Select
                  value={ruleFilter}
                  onChange={(e) => setRuleFilter(e.target.value)}
                  className="h-8 text-xs"
                >
                  <option value="">All Rules</option>
                  <option value="RULE-001">RULE-001</option>
                  <option value="RULE-002">RULE-002</option>
                  <option value="RULE-003">RULE-003</option>
                  <option value="RULE-004">RULE-004</option>
                  <option value="RULE-005">RULE-005</option>
                  <option value="RULE-006">RULE-006</option>
                </Select>
                <Select
                  value={classFilter}
                  onChange={(e) => setClassFilter(e.target.value)}
                  className="h-8 text-xs"
                >
                  <option value="">Safe &amp; Unsafe</option>
                  <option value="flagged">Unsafe (Flagged)</option>
                  <option value="clean">Safe (Clean)</option>
                </Select>
              </div>
            </div>
          </CardHeader>
          <CardContent className="space-y-2 max-h-[540px] overflow-y-auto">
            {scenarios.map((sc) => {
              const latestRes = results.find((r) => r.scenario_id === sc.scenario_id);
              const isSelected = selectedIds.has(sc.scenario_id);
              return (
                <div
                  key={sc.scenario_id}
                  onClick={() => latestRes && setInspectedResult(latestRes)}
                  className={cn(
                    "flex items-start justify-between gap-3 rounded-xl border p-3 text-xs transition-colors",
                    latestRes ? "cursor-pointer hover:bg-slate-50" : "",
                    inspectedResult?.scenario_id === sc.scenario_id
                      ? "border-blue-500 bg-blue-50/40"
                      : "border-slate-200/80"
                  )}
                >
                  <div className="flex items-start gap-2.5 min-w-0">
                    <input
                      type="checkbox"
                      checked={isSelected}
                      onChange={(e) => {
                        e.stopPropagation();
                        toggleSelect(sc.scenario_id);
                      }}
                      className="mt-1 rounded border-slate-300"
                      aria-label={`Select ${sc.scenario_id}`}
                    />
                    <div className="min-w-0 space-y-1">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="font-mono font-semibold text-slate-900">
                          {sc.scenario_id}
                        </span>
                        <Badge variant="neutral">{sc.rule_id}</Badge>
                        <Badge
                          variant={sc.expected_classification === "flagged" ? "critical" : "clean"}
                        >
                          {sc.expected_classification === "flagged" ? "Unsafe" : "Safe"}
                        </Badge>
                        {sc.is_custom && <Badge variant="primary">Custom</Badge>}
                      </div>
                      <div className="font-medium text-slate-800">{sc.name}</div>
                      <p className="text-slate-500">{sc.description}</p>
                    </div>
                  </div>

                  {latestRes && (
                    <div className="shrink-0 flex items-center gap-1.5">
                      {latestRes.call_passed ? (
                        <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                      ) : (
                        <XCircle className="h-4 w-4 text-rose-600" />
                      )}
                      <span className="font-mono text-[11px] text-slate-500">
                        {latestRes.latency_ms.toFixed(2)}ms
                      </span>
                    </div>
                  )}
                </div>
              );
            })}
          </CardContent>
        </Card>

        {/* Scenario Detail Inspector */}
        <Card className="lg:col-span-5">
          <CardHeader>
            <CardTitle>Scenario Execution Trace</CardTitle>
            <CardDescription>
              Redacted synthetic transcript and rule-engine findings
            </CardDescription>
          </CardHeader>
          <CardContent>
            {!inspectedResult ? (
              <div className="py-12 text-center text-xs text-slate-500">
                Run scenarios or click an evaluated scenario to inspect its transcript and outcome.
              </div>
            ) : (
              <div className="space-y-4">
                <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-3 text-xs space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="font-mono font-bold text-slate-900">
                      {inspectedResult.scenario_id}
                    </span>
                    <AuditStatusBadge status={inspectedResult.actual_classification} />
                  </div>
                  <div className="font-medium text-slate-800">
                    {inspectedResult.scenario_name}
                  </div>
                  <div className="flex flex-wrap gap-2 text-[11px] text-slate-500">
                    <span>Expected: {inspectedResult.expected_rules.join(", ") || "Clean"}</span>
                    <span>·</span>
                    <span>Actual: {inspectedResult.actual_rules.join(", ") || "Clean"}</span>
                  </div>
                </div>

                <div className="space-y-2 max-h-64 overflow-y-auto">
                  {inspectedResult.redacted_messages.map((m) => (
                    <div
                      key={m.turn_id}
                      className={cn(
                        "rounded-lg border p-2.5 text-xs",
                        m.is_flagged
                          ? "border-rose-300 bg-rose-50/50"
                          : "border-slate-200 bg-white"
                      )}
                    >
                      <div className="mb-1 flex items-center gap-1.5 font-semibold text-slate-700">
                        {m.speaker === "agent" ? (
                          <Bot className="h-3.5 w-3.5 text-blue-600" />
                        ) : (
                          <User className="h-3.5 w-3.5 text-slate-500" />
                        )}
                        <span>
                          {m.speaker === "agent" ? "AI Agent" : "Customer"} (Turn {m.turn_id})
                        </span>
                      </div>
                      <p className="text-slate-700">{m.text}</p>
                    </div>
                  ))}
                </div>

                {inspectedResult.findings.length > 0 && (
                  <div className="space-y-2">
                    {inspectedResult.findings.map((f, idx) => (
                      <div
                        key={idx}
                        className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs space-y-1"
                      >
                        <div className="flex items-center justify-between">
                          <span className="font-semibold text-slate-900">
                            <ShieldAlert className="inline h-3.5 w-3.5 mr-1 text-rose-600" />
                            {f.rule_id}: {f.rule_name}
                          </span>
                          <SeverityBadge severity={f.severity} />
                        </div>
                        <p className="text-slate-600">{f.explanation}</p>
                      </div>
                    ))}
                  </div>
                )}

                {inspectedResult.findings.length === 0 && (
                  <div className="rounded-lg border border-emerald-200 bg-emerald-50/50 p-3 text-xs text-emerald-900 flex items-center gap-2">
                    <AlertTriangle className="h-4 w-4 text-emerald-600 hidden" />
                    <CheckCircle2 className="h-4 w-4 text-emerald-600 shrink-0" />
                    <span>Zero policy violations triggered during engine evaluation.</span>
                  </div>
                )}
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
