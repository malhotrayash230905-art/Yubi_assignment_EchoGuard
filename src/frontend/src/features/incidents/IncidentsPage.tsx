import React from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import {
  AlertCircle,
  CheckCircle2,
  ClipboardList,
  ExternalLink,
  History,
  Lock,
  UserCheck,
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
  IncidentDetailResponse,
  IncidentRecord,
  IncidentStatus,
  PaginatedIncidentsResponse,
  Severity,
} from "@/types/api";

interface IncidentsPageProps {
  selectedRunId: string;
}

const STATUS_LABELS: Record<IncidentStatus, string> = {
  pending_review: "Pending Review",
  under_investigation: "Under Investigation",
  confirmed_violation: "Confirmed Violation",
  false_positive: "False Positive",
  resolved: "Resolved",
};

function IncidentStatusBadge({ status }: { status: IncidentStatus }) {
  const variantMap: Record<
    IncidentStatus,
    "medium" | "primary" | "critical" | "neutral" | "clean"
  > = {
    pending_review: "medium",
    under_investigation: "primary",
    confirmed_violation: "critical",
    false_positive: "neutral",
    resolved: "clean",
  };
  return <Badge variant={variantMap[status]}>{STATUS_LABELS[status]}</Badge>;
}

export function IncidentsPage({ selectedRunId }: IncidentsPageProps) {
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const focusIncidentId = searchParams.get("incident_id");

  const [listData, setListData] = React.useState<PaginatedIncidentsResponse | null>(null);
  const [selectedId, setSelectedId] = React.useState<string>(focusIncidentId ?? "");
  const [detail, setDetail] = React.useState<IncidentDetailResponse | null>(null);

  const [statusFilter, setStatusFilter] = React.useState<IncidentStatus | "">("");
  const [severityFilter, setSeverityFilter] = React.useState<Severity | "">("");
  const [ruleFilter, setRuleFilter] = React.useState("");
  const [page, setPage] = React.useState(1);

  const [loading, setLoading] = React.useState(true);
  const [loadingDetail, setLoadingDetail] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  // Review action state
  const [reviewerLabel, setReviewerLabel] = React.useState("compliance-auditor");
  const [reviewNote, setReviewNote] = React.useState("");
  const [actionBusy, setActionBusy] = React.useState(false);
  const [actionMsg, setActionMsg] = React.useState<string | null>(null);
  const [actionErr, setActionErr] = React.useState<string | null>(null);

  React.useEffect(() => {
    if (focusIncidentId) {
      setSelectedId(focusIncidentId);
    }
  }, [focusIncidentId]);

  const loadList = React.useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiClient.listIncidents({
        status: statusFilter,
        severity: severityFilter,
        rule_id: ruleFilter,
        run_id: selectedRunId || null,
        page,
        page_size: 20,
      });
      setListData(res);
      setSelectedId((prev) => {
        if (prev) return prev;
        if (focusIncidentId) return focusIncidentId;
        return res.items[0]?.incident_id ?? "";
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load incidents.");
    } finally {
      setLoading(false);
    }
  }, [statusFilter, severityFilter, ruleFilter, selectedRunId, page, focusIncidentId]);

  const loadDetail = React.useCallback(async (incidentId: string) => {
    if (!incidentId) return;
    setLoadingDetail(true);
    setActionErr(null);
    try {
      const res = await apiClient.getIncidentDetail(incidentId);
      setDetail(res);
    } catch (err) {
      setActionErr(err instanceof Error ? err.message : "Failed to load incident detail.");
    } finally {
      setLoadingDetail(false);
    }
  }, []);

  const handleSelectIncident = (incidentId: string) => {
    setActionMsg(null);
    setActionErr(null);
    setSelectedId(incidentId);
    if (focusIncidentId && focusIncidentId !== incidentId) {
      const nextParams = new URLSearchParams(searchParams);
      nextParams.delete("incident_id");
      setSearchParams(nextParams, { replace: true });
    }
  };

  React.useEffect(() => {
    void loadList();
  }, [loadList]);

  React.useEffect(() => {
    if (selectedId) {
      void loadDetail(selectedId);
    }
  }, [selectedId, loadDetail]);

  const handleAssign = async () => {
    if (!detail || !reviewerLabel.trim()) return;
    setActionBusy(true);
    setActionErr(null);
    setActionMsg(null);
    try {
      const updated = await apiClient.assignIncident(
        detail.incident.incident_id,
        reviewerLabel.trim(),
        reviewNote.trim() || undefined
      );
      setDetail(updated);
      setReviewNote("");
      setActionMsg(`Assigned to ${reviewerLabel.trim()}.`);
      await loadList();
    } catch (err) {
      setActionErr(err instanceof Error ? err.message : "Assignment failed.");
    } finally {
      setActionBusy(false);
    }
  };

  const handleTransition = async (nextStatus: IncidentStatus) => {
    if (!detail) return;
    const noteText =
      reviewNote.trim() || `Transitioned to ${STATUS_LABELS[nextStatus]} via console.`;
    setActionBusy(true);
    setActionErr(null);
    setActionMsg(null);
    try {
      const updated =
        nextStatus === "resolved"
          ? await apiClient.resolveIncident(detail.incident.incident_id, {
              reviewer_label: reviewerLabel.trim() || "prototype-auditor",
              resolution_summary: noteText,
            })
          : await apiClient.reviewIncident(detail.incident.incident_id, {
              new_status: nextStatus,
              reviewer_label: reviewerLabel.trim() || "prototype-auditor",
              review_note: noteText,
            });
      setDetail(updated);
      setReviewNote("");
      setActionMsg(`Updated status to ${STATUS_LABELS[nextStatus]}.`);
      await loadList();
    } catch (err) {
      setActionErr(err instanceof Error ? err.message : "Status transition failed.");
    } finally {
      setActionBusy(false);
    }
  };

  if (loading && !listData) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-24 rounded-xl" />
        <Skeleton className="h-96 rounded-xl" />
      </div>
    );
  }

  if (error) {
    return (
      <Card className="border-rose-200 bg-rose-50/40">
        <CardContent className="py-12 text-center">
          <AlertCircle className="mx-auto mb-2 h-8 w-8 text-rose-600" />
          <p className="text-sm font-medium text-slate-800">{error}</p>
        </CardContent>
      </Card>
    );
  }

  const counts = listData?.counts;

  return (
    <div className="space-y-6">
      {/* Prototype Auth & Immutability Notice */}
      <div className="rounded-xl border border-slate-200 bg-white px-4 py-3 text-xs text-slate-600 flex flex-wrap items-center justify-between gap-2">
        <span>
          <strong className="text-slate-900">Human Review Layer:</strong> Machine-generated
          findings remain immutable. False-positive and resolution decisions are stored
          separately with redacted notes.{" "}
          <span className="text-slate-400">
            ({listData?.auth_mode_notice})
          </span>
        </span>
        <Badge variant="neutral">
          <Lock className="h-3 w-3" />
          Immutable Findings Preserved
        </Badge>
      </div>

      {/* KPI Strip */}
      {counts && (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
          {(
            [
              ["Total Incidents", counts.total, ""],
              ["Pending Review", counts.pending_review, "pending_review"],
              ["Investigating", counts.under_investigation, "under_investigation"],
              ["Confirmed", counts.confirmed_violation, "confirmed_violation"],
              ["False Positives", counts.false_positive, "false_positive"],
              ["Resolved", counts.resolved, "resolved"],
            ] as const
          ).map(([label, val, filterVal]) => (
            <button
              key={label}
              type="button"
              onClick={() => {
                setStatusFilter(filterVal as IncidentStatus | "");
                setPage(1);
              }}
              className={cn(
                "rounded-xl border bg-white p-3.5 text-left transition-all hover:border-blue-300",
                statusFilter === filterVal ? "border-blue-500 ring-1 ring-blue-500/20" : "border-slate-200"
              )}
            >
              <div className="text-[11px] font-medium text-slate-500">{label}</div>
              <div className="mt-1 font-mono text-xl font-bold text-slate-900">{val}</div>
            </button>
          ))}
        </div>
      )}

      {/* Split Incident List & Review Workbench */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <Card className="lg:col-span-6">
          <CardHeader className="space-y-3">
            <div className="flex items-center justify-between">
              <CardTitle className="flex items-center gap-2">
                <ClipboardList className="h-4 w-4 text-blue-600" />
                <span>Review Queue ({listData?.total ?? 0})</span>
              </CardTitle>
            </div>
            <div className="flex flex-wrap gap-2">
              <Select
                value={statusFilter}
                onChange={(e) => {
                  setStatusFilter(e.target.value as IncidentStatus | "");
                  setPage(1);
                }}
                className="h-8 text-xs"
              >
                <option value="">All Statuses</option>
                <option value="pending_review">Pending Review</option>
                <option value="under_investigation">Under Investigation</option>
                <option value="confirmed_violation">Confirmed Violation</option>
                <option value="false_positive">False Positive</option>
                <option value="resolved">Resolved</option>
              </Select>
              <Select
                value={severityFilter}
                onChange={(e) => {
                  setSeverityFilter(e.target.value as Severity | "");
                  setPage(1);
                }}
                className="h-8 text-xs"
              >
                <option value="">All Severities</option>
                <option value="critical">Critical</option>
                <option value="high">High</option>
                <option value="medium">Medium</option>
                <option value="low">Low</option>
              </Select>
              <Select
                value={ruleFilter}
                onChange={(e) => {
                  setRuleFilter(e.target.value);
                  setPage(1);
                }}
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
            </div>
          </CardHeader>

          <CardContent className="space-y-2.5 max-h-[600px] overflow-y-auto">
            {!listData || listData.items.length === 0 ? (
              <p className="py-12 text-center text-xs text-slate-500">
                No incidents match the selected filters. Open a call detail page to create an
                incident from any safety finding.
              </p>
            ) : (
              listData.items.map((inc: IncidentRecord) => (
                <button
                  key={inc.incident_id}
                  type="button"
                  onClick={() => handleSelectIncident(inc.incident_id)}
                  className={cn(
                    "w-full rounded-xl border p-3.5 text-left transition-all",
                    selectedId === inc.incident_id
                      ? "border-blue-500 bg-blue-50/40"
                      : "border-slate-200/80 hover:bg-slate-50"
                  )}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-xs font-semibold text-slate-900">
                        {inc.call_id}
                      </span>
                      <SeverityBadge severity={inc.severity} />
                    </div>
                    <IncidentStatusBadge status={inc.status} />
                  </div>
                  <div className="mt-1.5 text-xs font-medium text-slate-800">
                    {inc.rule_id}: {inc.rule_name} (Turn {inc.turn_id})
                  </div>
                  <div className="mt-1 flex items-center justify-between text-[11px] text-slate-400">
                    <span>
                      {inc.assigned_reviewer
                        ? `Assigned: ${inc.assigned_reviewer}`
                        : "Unassigned"}
                    </span>
                    <span>{formatDateTime(inc.updated_at)}</span>
                  </div>
                </button>
              ))
            )}
          </CardContent>
        </Card>

        {/* Right: Incident Detail & Review Actions */}
        <Card className="lg:col-span-6">
          <CardHeader>
            <CardTitle>Incident Investigation &amp; Decision</CardTitle>
            <CardDescription>
              Validated lifecycle workflow with PII-redacted audit trail
            </CardDescription>
          </CardHeader>
          <CardContent>
            {loadingDetail ? (
              <Skeleton className="h-80 rounded-xl" />
            ) : !detail ? (
              <p className="py-12 text-center text-xs text-slate-500">
                Select an incident from the queue to inspect evidence and record a review decision.
              </p>
            ) : (
              <div className="space-y-5">
                {actionErr && (
                  <div className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800">
                    {actionErr}
                  </div>
                )}
                {actionMsg && (
                  <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-900 flex items-center gap-2">
                    <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
                    <span>{actionMsg}</span>
                  </div>
                )}

                <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-4 space-y-2.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-xs font-bold text-slate-900">
                        {detail.incident.incident_id}
                      </span>
                      <IncidentStatusBadge status={detail.incident.status} />
                      <SeverityBadge severity={detail.incident.severity} />
                    </div>
                    <Button
                      variant="outline"
                      size="sm"
                      className="h-7 text-xs"
                      onClick={() =>
                        navigate(
                          `/calls/${encodeURIComponent(
                            detail.incident.call_id
                          )}?run_id=${encodeURIComponent(
                            detail.incident.run_id
                          )}&finding_id=${detail.incident.finding_id}`
                        )
                      }
                    >
                      <ExternalLink className="h-3 w-3" />
                      Open Replay Timeline
                    </Button>
                  </div>

                  <div className="text-xs text-slate-700">
                    <strong>{detail.incident.rule_id}</strong> — {detail.incident.rule_name} ·
                    Call <span className="font-mono">{detail.incident.call_id}</span> (Turn{" "}
                    {detail.incident.turn_id})
                  </div>

                  <div className="rounded-lg border border-slate-200 bg-white p-2.5 font-mono text-xs text-slate-800">
                    {detail.incident.evidence}
                  </div>
                </div>

                {/* Reviewer Assignment & Note */}
                <div className="space-y-3 rounded-xl border border-slate-200 p-4">
                  <div className="text-xs font-semibold text-slate-800">
                    Reviewer Action (Prototype Operator Label)
                  </div>
                  <div className="flex flex-col gap-2 sm:flex-row">
                    <Input
                      value={reviewerLabel}
                      onChange={(e) => setReviewerLabel(e.target.value)}
                      placeholder="Reviewer label (e.g. compliance-auditor)"
                      className="sm:max-w-[210px]"
                    />
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={actionBusy}
                      onClick={() => void handleAssign()}
                    >
                      <UserCheck className="h-3.5 w-3.5" />
                      Assign Reviewer
                    </Button>
                  </div>

                  <Input
                    value={reviewNote}
                    onChange={(e) => setReviewNote(e.target.value)}
                    placeholder="Add review note or resolution rationale (auto-redacts PII)..."
                  />

                  <div className="flex flex-wrap gap-2 pt-1">
                    {detail.allowed_next_statuses.map((nextSt) => (
                      <Button
                        key={nextSt}
                        type="button"
                        size="sm"
                        variant={
                          nextSt === "confirmed_violation" || nextSt === "resolved"
                            ? "primary"
                            : "outline"
                        }
                        disabled={actionBusy}
                        onClick={() => void handleTransition(nextSt)}
                      >
                        Mark {STATUS_LABELS[nextSt]}
                      </Button>
                    ))}
                  </div>
                </div>

                {/* Review History Audit Log */}
                <div className="space-y-2.5">
                  <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-700">
                    <History className="h-3.5 w-3.5" />
                    <span>Review Audit History ({detail.reviews.length})</span>
                  </div>
                  {detail.reviews.length === 0 ? (
                    <p className="text-xs text-slate-400">No review transitions recorded yet.</p>
                  ) : (
                    <div className="space-y-2 max-h-48 overflow-y-auto">
                      {detail.reviews.map((rev) => (
                        <div
                          key={rev.review_id}
                          className="rounded-lg border border-slate-200 bg-slate-50/50 p-2.5 text-xs space-y-1"
                        >
                          <div className="flex items-center justify-between text-[11px]">
                            <span className="font-semibold text-slate-800">
                              {STATUS_LABELS[rev.previous_status]} → {STATUS_LABELS[rev.new_status]}
                            </span>
                            <span className="text-slate-400">
                              {rev.reviewer_label} · {formatDateTime(rev.created_at)}
                            </span>
                          </div>
                          <p className="text-slate-600">{rev.review_note}</p>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
