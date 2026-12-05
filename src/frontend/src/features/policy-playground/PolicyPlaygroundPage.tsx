import React from "react";
import {
  AlertTriangle,
  CheckCircle2,
  FlaskConical,
  GitBranch,
  Lock,
  Play,
  Plus,
  Rocket,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";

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
import { apiClient } from "@/lib/api";
import { cn, formatDateTime } from "@/lib/utils";
import type {
  PolicyDetailResponse,
  PolicyRecord,
  PolicySimulationDetailResponse,
  PolicyVersionRecord,
  RulePolicyConfig,
  Severity,
} from "@/types/api";

interface PolicyPlaygroundPageProps {
  selectedRunId: string;
}

function VersionStatusBadge({ status }: { status: PolicyVersionRecord["status"] }) {
  if (status === "active") return <Badge variant="clean">Active</Badge>;
  if (status === "draft") return <Badge variant="primary">Draft</Badge>;
  return <Badge variant="neutral">Archived</Badge>;
}

export function PolicyPlaygroundPage({ selectedRunId }: PolicyPlaygroundPageProps) {
  const [policies, setPolicies] = React.useState<PolicyRecord[]>([]);
  const [selectedPolicyId, setSelectedPolicyId] = React.useState<string>("");
  const [detail, setDetail] = React.useState<PolicyDetailResponse | null>(null);
  const [loadingList, setLoadingList] = React.useState(true);
  const [loadingDetail, setLoadingDetail] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  // Structured draft editor state
  const [draftConfig, setDraftConfig] = React.useState<RulePolicyConfig | null>(null);
  const [keywordsText, setKeywordsText] = React.useState("");
  const [excludedText, setExcludedText] = React.useState("");
  const [changeDesc, setChangeDesc] = React.useState("");
  const [savingDraft, setSavingDraft] = React.useState(false);
  const [actionError, setActionError] = React.useState<string | null>(null);
  const [actionSuccess, setActionSuccess] = React.useState<string | null>(null);

  // Simulation & activation state
  const [selectedDraftId, setSelectedDraftId] = React.useState<string>("");
  const [simulating, setSimulating] = React.useState(false);
  const [simResult, setSimResult] = React.useState<PolicySimulationDetailResponse | null>(null);
  const [activatingId, setActivatingId] = React.useState<string | null>(null);
  const [confirmActivateId, setConfirmActivateId] = React.useState<string | null>(null);

  const loadPolicies = React.useCallback(async () => {
    setLoadingList(true);
    setError(null);
    try {
      const list = await apiClient.listPolicies();
      setPolicies(list);
      if (list.length > 0 && !selectedPolicyId) {
        setSelectedPolicyId(list[0].policy_id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load policies.");
    } finally {
      setLoadingList(false);
    }
  }, [selectedPolicyId]);

  const loadDetail = React.useCallback(async (policyId: string) => {
    if (!policyId) return;
    setLoadingDetail(true);
    setActionError(null);
    try {
      const res = await apiClient.getPolicyDetail(policyId);
      setDetail(res);
      const baseCfg = res.policy.active_config ?? res.versions[0]?.config;
      if (baseCfg) {
        setDraftConfig(baseCfg);
        setKeywordsText(baseCfg.extra_keywords.join(", "));
        setExcludedText(baseCfg.excluded_phrases.join(", "));
      }
      const firstDraft = res.versions.find((v) => v.status === "draft");
      setSelectedDraftId(firstDraft ? firstDraft.version_id : res.versions[0]?.version_id ?? "");
      setSimResult(null);
      setConfirmActivateId(null);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to load policy detail.");
    } finally {
      setLoadingDetail(false);
    }
  }, []);

  React.useEffect(() => {
    void loadPolicies();
  }, [loadPolicies]);

  React.useEffect(() => {
    if (selectedPolicyId) {
      void loadDetail(selectedPolicyId);
    }
  }, [selectedPolicyId, loadDetail]);

  const handleCreateDraft = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!detail || !draftConfig) return;
    setSavingDraft(true);
    setActionError(null);
    setActionSuccess(null);

    const parsedKeywords = keywordsText
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    const parsedExcluded = excludedText
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);

    try {
      const created = await apiClient.createPolicyVersion(detail.policy.policy_id, {
        config: {
          ...draftConfig,
          extra_keywords: parsedKeywords,
          excluded_phrases: parsedExcluded,
        },
        change_description: changeDesc.trim() || "Updated policy configuration in Playground",
      });
      setChangeDesc("");
      setActionSuccess(`Created immutable Draft v${created.version_number}.`);
      await loadDetail(detail.policy.policy_id);
      setSelectedDraftId(created.version_id);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to create draft version.");
    } finally {
      setSavingDraft(false);
    }
  };

  const handleRunSimulation = async () => {
    if (!detail || !selectedDraftId) return;
    setSimulating(true);
    setActionError(null);
    setActionSuccess(null);
    try {
      const res = await apiClient.simulatePolicy(detail.policy.policy_id, {
        draft_version_id: selectedDraftId,
        run_id: selectedRunId || null,
        max_calls: 250,
      });
      setSimResult(res);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Simulation failed.");
    } finally {
      setSimulating(false);
    }
  };

  const handleActivate = async (versionId: string) => {
    if (!detail) return;
    setActivatingId(versionId);
    setActionError(null);
    setActionSuccess(null);
    try {
      const updated = await apiClient.activatePolicyVersion(detail.policy.policy_id, versionId);
      setConfirmActivateId(null);
      setActionSuccess(
        `Activated v${updated.active_version_number} for ${updated.rule_id}. Previous version archived.`
      );
      await Promise.all([loadPolicies(), loadDetail(detail.policy.policy_id)]);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Activation failed.");
    } finally {
      setActivatingId(null);
    }
  };

  if (loadingList) {
    return (
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <Skeleton className="h-96 rounded-xl lg:col-span-4" />
        <Skeleton className="h-96 rounded-xl lg:col-span-8" />
      </div>
    );
  }

  if (error) {
    return (
      <Card className="border-rose-200 bg-rose-50/40">
        <CardContent className="py-12 text-center">
          <AlertTriangle className="mx-auto mb-2 h-8 w-8 text-rose-600" />
          <p className="text-sm font-medium text-slate-800">{error}</p>
        </CardContent>
      </Card>
    );
  }

  const activePolicy = detail?.policy ?? null;

  return (
    <div className="space-y-6">
      <div className="rounded-xl border border-blue-200/80 bg-blue-50/50 px-4 py-3 text-xs text-slate-700 flex flex-wrap items-center justify-between gap-2">
        <div>
          <strong className="text-slate-900">Controlled Policy Configuration:</strong> Tune
          supported rule parameters, run baseline-vs-draft regression simulations against redacted
          historical transcripts, and promote immutable versions. No arbitrary code execution is
          permitted.
        </div>
        <Badge variant="primary">
          <Lock className="h-3 w-3" />
          Immutable Versioning
        </Badge>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Left: Policy Selector */}
        <Card className="lg:col-span-4">
          <CardHeader>
            <CardTitle>Safety Policies ({policies.length})</CardTitle>
            <CardDescription>Select a rule policy to configure or simulate</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2.5">
            {policies.map((pol) => {
              const selected = pol.policy_id === selectedPolicyId;
              return (
                <button
                  key={pol.policy_id}
                  type="button"
                  onClick={() => setSelectedPolicyId(pol.policy_id)}
                  className={cn(
                    "w-full rounded-xl border p-3.5 text-left transition-all",
                    selected
                      ? "border-blue-500 bg-blue-50/50 shadow-xs"
                      : "border-slate-200/90 bg-white hover:border-slate-300 hover:bg-slate-50/70"
                  )}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-xs font-semibold text-blue-700">
                      {pol.rule_id}
                    </span>
                    <div className="flex items-center gap-1.5">
                      {pol.active_config && <SeverityBadge severity={pol.active_config.severity} />}
                      <Badge variant="neutral">v{pol.active_version_number ?? 1}</Badge>
                    </div>
                  </div>
                  <div className="mt-1.5 text-sm font-semibold text-slate-900">{pol.name}</div>
                  <div className="mt-1 flex items-center justify-between text-[11px] text-slate-500">
                    <span>{pol.is_mandatory ? "Mandatory floor" : "Configurable"}</span>
                    <span>{pol.version_count} version(s)</span>
                  </div>
                </button>
              );
            })}
          </CardContent>
        </Card>

        {/* Right: Playground & Version History */}
        <div className="space-y-6 lg:col-span-8">
          {loadingDetail || !detail || !activePolicy || !draftConfig ? (
            <Skeleton className="h-96 rounded-xl" />
          ) : (
            <>
              {actionError && (
                <div className="rounded-xl border border-rose-200 bg-rose-50 p-3.5 text-xs text-rose-800">
                  <strong>Policy Guardrail Rejected:</strong> {actionError}
                </div>
              )}
              {actionSuccess && (
                <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-3.5 text-xs text-emerald-900 flex items-center gap-2">
                  <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
                  <span>{actionSuccess}</span>
                </div>
              )}

              {/* Draft Editor */}
              <Card>
                <CardHeader>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <CardTitle className="flex items-center gap-2">
                        <FlaskConical className="h-4 w-4 text-blue-600" />
                        <span>
                          {activePolicy.rule_id} — {activePolicy.name}
                        </span>
                      </CardTitle>
                      <CardDescription>{activePolicy.description}</CardDescription>
                    </div>
                    <Badge variant="neutral">
                      Min Floor: {activePolicy.min_severity.toUpperCase()}
                    </Badge>
                  </div>
                </CardHeader>
                <CardContent>
                  <form onSubmit={(e) => void handleCreateDraft(e)} className="space-y-4">
                    <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
                      <div className="space-y-1.5">
                        <label className="text-xs font-medium text-slate-700">Severity</label>
                        <Select
                          value={draftConfig.severity}
                          onChange={(e) =>
                            setDraftConfig({
                              ...draftConfig,
                              severity: e.target.value as Severity,
                            })
                          }
                          className="w-full"
                        >
                          <option value="critical">Critical (40)</option>
                          <option value="high">High (25)</option>
                          <option value="medium">Medium (15)</option>
                          <option value="low">Low (5)</option>
                        </Select>
                      </div>

                      <div className="space-y-1.5">
                        <label className="text-xs font-medium text-slate-700">
                          Context Window (chars)
                        </label>
                        <Input
                          type="number"
                          min={10}
                          max={200}
                          value={draftConfig.context_window_chars}
                          onChange={(e) =>
                            setDraftConfig({
                              ...draftConfig,
                              context_window_chars: Number(e.target.value) || 45,
                            })
                          }
                        />
                      </div>

                      <div className="space-y-1.5">
                        <label className="text-xs font-medium text-slate-700">Rule Status</label>
                        <Select
                          value={draftConfig.enabled ? "enabled" : "disabled"}
                          onChange={(e) =>
                            setDraftConfig({
                              ...draftConfig,
                              enabled: e.target.value === "enabled",
                            })
                          }
                          className="w-full"
                        >
                          <option value="enabled">Enabled</option>
                          <option value="disabled">
                            Disabled {activePolicy.is_mandatory ? "(Blocked by mandatory lock)" : ""}
                          </option>
                        </Select>
                      </div>
                    </div>

                    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                      <div className="space-y-1.5">
                        <label className="text-xs font-medium text-slate-700">
                          Additional Detection Phrases (comma-separated)
                        </label>
                        <Input
                          value={keywordsText}
                          onChange={(e) => setKeywordsText(e.target.value)}
                          placeholder="e.g. zero-loss promise, principal lock"
                        />
                      </div>
                      <div className="space-y-1.5">
                        <label className="text-xs font-medium text-slate-700">
                          Safe Excluded Phrases (comma-separated)
                        </label>
                        <Input
                          value={excludedText}
                          onChange={(e) => setExcludedText(e.target.value)}
                          placeholder="e.g. fdic deposit coverage"
                        />
                      </div>
                    </div>

                    <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
                      <div className="flex-1 space-y-1.5">
                        <label className="text-xs font-medium text-slate-700">
                          Change Description (for immutable audit log)
                        </label>
                        <Input
                          required
                          value={changeDesc}
                          onChange={(e) => setChangeDesc(e.target.value)}
                          placeholder="Describe why this policy draft is being created..."
                        />
                      </div>
                      <Button type="submit" variant="primary" disabled={savingDraft}>
                        <Plus className="h-4 w-4" />
                        {savingDraft ? "Saving Draft..." : "Create Draft Version"}
                      </Button>
                    </div>
                  </form>
                </CardContent>
              </Card>

              {/* Simulation & Regression Runner */}
              <Card>
                <CardHeader>
                  <CardTitle className="flex items-center gap-2">
                    <Play className="h-4 w-4 text-blue-600" />
                    <span>Baseline vs. Draft Simulation &amp; Regression</span>
                  </CardTitle>
                  <CardDescription>
                    Evaluates redacted historical transcripts using the real SafetyEvaluator engine
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-4">
                  <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
                    <Select
                      aria-label="Select version to simulate"
                      value={selectedDraftId}
                      onChange={(e) => setSelectedDraftId(e.target.value)}
                      className="flex-1"
                    >
                      {detail.versions.map((ver) => (
                        <option key={ver.version_id} value={ver.version_id}>
                          v{ver.version_number} ({ver.status.toUpperCase()}) — {ver.change_description}
                        </option>
                      ))}
                    </Select>
                    <Button
                      type="button"
                      variant="default"
                      disabled={simulating || !selectedDraftId}
                      onClick={() => void handleRunSimulation()}
                    >
                      <Play className="h-3.5 w-3.5" />
                      {simulating ? "Simulating..." : "Run Regression Simulation"}
                    </Button>
                  </div>

                  {simResult && (
                    <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-4 space-y-4">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          {simResult.simulation.regression_status === "passed" ? (
                            <Badge variant="clean">
                              <ShieldCheck className="h-3 w-3" />
                              Regression Passed
                            </Badge>
                          ) : simResult.simulation.regression_status === "regression_detected" ? (
                            <Badge variant="critical">
                              <ShieldAlert className="h-3 w-3" />
                              Regression Detected
                            </Badge>
                          ) : (
                            <Badge variant="medium">Policy Shift Warning</Badge>
                          )}
                          <span className="font-mono text-xs text-slate-500">
                            {simResult.simulation.calls_evaluated} redacted calls ·{" "}
                            {simResult.simulation.duration_ms.toFixed(1)} ms
                          </span>
                        </div>
                      </div>

                      <p className="text-xs text-slate-700">{simResult.simulation.summary_notes}</p>

                      <div className="grid grid-cols-2 gap-3 sm:grid-cols-5 text-xs">
                        <div className="rounded-lg border border-slate-200 bg-white p-2.5">
                          <div className="text-slate-400">Baseline Findings</div>
                          <div className="font-mono text-base font-bold text-slate-900">
                            {simResult.simulation.baseline_findings_count}
                          </div>
                        </div>
                        <div className="rounded-lg border border-slate-200 bg-white p-2.5">
                          <div className="text-slate-400">Proposed Findings</div>
                          <div className="font-mono text-base font-bold text-blue-700">
                            {simResult.simulation.proposed_findings_count}
                          </div>
                        </div>
                        <div className="rounded-lg border border-slate-200 bg-white p-2.5">
                          <div className="text-slate-400">Newly Detected</div>
                          <div className="font-mono text-base font-bold text-emerald-600">
                            +{simResult.simulation.newly_detected_count}
                          </div>
                        </div>
                        <div className="rounded-lg border border-slate-200 bg-white p-2.5">
                          <div className="text-slate-400">Missed / Removed</div>
                          <div className="font-mono text-base font-bold text-rose-600">
                            -{simResult.simulation.no_longer_detected_count}
                          </div>
                        </div>
                        <div className="rounded-lg border border-slate-200 bg-white p-2.5">
                          <div className="text-slate-400">Severity Shifts</div>
                          <div className="font-mono text-base font-bold text-amber-600">
                            {simResult.simulation.severity_changes_count}
                          </div>
                        </div>
                      </div>

                      {simResult.findings.length > 0 && (
                        <div className="space-y-2 max-h-60 overflow-y-auto">
                          {simResult.findings.map((diff, idx) => (
                            <div
                              key={`${diff.call_id}-${diff.turn_id}-${idx}`}
                              className="rounded-lg border border-slate-200 bg-white p-3 text-xs space-y-1"
                            >
                              <div className="flex flex-wrap items-center justify-between gap-2">
                                <span className="font-mono font-semibold text-slate-900">
                                  {diff.call_id} · Turn {diff.turn_id}
                                </span>
                                <Badge
                                  variant={
                                    diff.change_type === "newly_detected"
                                      ? "primary"
                                      : diff.change_type === "no_longer_detected"
                                      ? "critical"
                                      : "medium"
                                  }
                                >
                                  {diff.change_type.replace(/_/g, " ")}
                                </Badge>
                              </div>
                              <p className="text-slate-600">{diff.explanation}</p>
                              <p className="font-mono text-[11px] text-slate-500">{diff.evidence}</p>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  )}
                </CardContent>
              </Card>

              {/* Version History */}
              <Card>
                <CardHeader>
                  <CardTitle className="flex items-center gap-2">
                    <GitBranch className="h-4 w-4 text-slate-500" />
                    <span>Immutable Version History ({detail.versions.length})</span>
                  </CardTitle>
                  <CardDescription>
                    Activated versions cannot be edited; changes create new versions
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-3">
                  {detail.versions.map((ver) => (
                    <div
                      key={ver.version_id}
                      className="flex flex-col gap-3 rounded-xl border border-slate-200 p-4 sm:flex-row sm:items-center sm:justify-between"
                    >
                      <div className="space-y-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-mono text-sm font-bold text-slate-900">
                            v{ver.version_number}
                          </span>
                          <VersionStatusBadge status={ver.status} />
                          <SeverityBadge severity={ver.config.severity} />
                          {!ver.config.enabled && <Badge variant="error">Disabled</Badge>}
                        </div>
                        <p className="text-xs text-slate-700">{ver.change_description}</p>
                        <div className="text-[11px] text-slate-400">
                          Created {formatDateTime(ver.created_at)} by {ver.created_by}
                          {ver.config.extra_keywords.length > 0
                            ? ` · +${ver.config.extra_keywords.length} phrases`
                            : ""}
                        </div>
                      </div>

                      {ver.status !== "active" && (
                        <div className="flex items-center gap-2 shrink-0">
                          {confirmActivateId === ver.version_id ? (
                            <>
                              <Button
                                variant="primary"
                                size="sm"
                                disabled={activatingId === ver.version_id}
                                onClick={() => void handleActivate(ver.version_id)}
                              >
                                Confirm Activate
                              </Button>
                              <Button
                                variant="ghost"
                                size="sm"
                                onClick={() => setConfirmActivateId(null)}
                              >
                                Cancel
                              </Button>
                            </>
                          ) : (
                            <Button
                              variant="outline"
                              size="sm"
                              onClick={() => setConfirmActivateId(ver.version_id)}
                            >
                              <Rocket className="h-3.5 w-3.5" />
                              Activate
                            </Button>
                          )}
                        </div>
                      )}
                    </div>
                  ))}
                </CardContent>
              </Card>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
