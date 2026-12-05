import React from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import {
  AlertOctagon,
  ArrowLeft,
  Bot,
  CheckCircle2,
  Clock,
  Lock,
  ShieldAlert,
  User,
  Wrench,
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
import { Skeleton } from "@/components/ui/skeleton";
import {
  AuditStatusBadge,
  ConsentBadge,
  SeverityBadge,
  SourceBadge,
} from "@/components/ui/status-badges";
import { apiClient } from "@/lib/api";
import { cn, formatDateTime } from "@/lib/utils";
import type { CallDetailResponse } from "@/types/api";

function renderRedactedText(text: string): React.ReactNode {
  const parts = text.split(/(\[REDACTED_[A-Z]+\])/g);
  return parts.map((part, idx) => {
    if (/^\[REDACTED_[A-Z]+\]$/.test(part)) {
      return (
        <span
          key={idx}
          className="mx-0.5 inline-flex items-center rounded bg-slate-900 px-1.5 py-0.5 font-mono text-[11px] font-medium text-amber-300"
        >
          {part}
        </span>
      );
    }
    return <React.Fragment key={idx}>{part}</React.Fragment>;
  });
}

export function CallDetailPage() {
  const { callId } = useParams<{ callId: string }>();
  const [searchParams] = useSearchParams();
  const runId = searchParams.get("run_id");
  const navigate = useNavigate();

  const [detail, setDetail] = React.useState<CallDetailResponse | null>(null);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);

  React.useEffect(() => {
    if (!callId) return;
    let cancelled = false;
    setLoading(true);
    setError(null);
    apiClient
      .getCallDetail(callId, runId)
      .then((res) => {
        if (!cancelled) setDetail(res);
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Failed to load call detail.");
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [callId, runId]);

  if (loading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-24 rounded-xl" />
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <Skeleton className="h-96 rounded-xl lg:col-span-7" />
          <Skeleton className="h-96 rounded-xl lg:col-span-5" />
        </div>
      </div>
    );
  }

  if (error || !detail) {
    return (
      <Card className="border-rose-200 bg-rose-50/40">
        <CardContent className="py-12 text-center">
          <AlertOctagon className="mx-auto mb-3 h-8 w-8 text-rose-600" />
          <h2 className="text-base font-semibold text-slate-900">
            {error ?? "Call record not found"}
          </h2>
          <Button
            variant="outline"
            size="sm"
            className="mt-4"
            onClick={() => navigate("/investigations")}
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to Investigations
          </Button>
        </CardContent>
      </Card>
    );
  }

  const findingsByTurn = new Map<string, typeof detail.findings>();
  for (const f of detail.findings) {
    const existing = findingsByTurn.get(f.turn_id) ?? [];
    existing.push(f);
    findingsByTurn.set(f.turn_id, existing);
  }

  const hasRedactedTokens = detail.messages.some((m) =>
    /\[REDACTED_[A-Z]+\]/.test(m.text)
  );

  return (
    <div className="space-y-6">
      {/* Header Summary Card */}
      <Card>
        <CardContent className="pt-5">
          <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
            <div className="space-y-2">
              <div className="flex items-center gap-2">
                <Button
                  variant="ghost"
                  size="sm"
                  className="-ml-2 h-7 px-2 text-xs text-slate-500"
                  onClick={() => navigate("/investigations")}
                >
                  <ArrowLeft className="h-3.5 w-3.5" />
                  Call Investigations
                </Button>
              </div>
              <div className="flex flex-wrap items-center gap-2.5">
                <h2 className="font-mono text-xl font-bold text-slate-900">
                  {detail.call_id}
                </h2>
                <AuditStatusBadge status={detail.audit_status} />
                <SeverityBadge severity={detail.max_severity} />
                <SourceBadge source={detail.source_type} />
              </div>
              <div className="flex flex-wrap items-center gap-x-5 gap-y-1 text-xs text-slate-500">
                <span>
                  Agent: <strong className="text-slate-800">{detail.agent_id}</strong>
                </span>
                <span>Started: {formatDateTime(detail.started_at)}</span>
                <span className="inline-flex items-center gap-1.5">
                  Consent: <ConsentBadge status={detail.consent_status} />
                </span>
                <span className="inline-flex items-center gap-1">
                  <Clock className="h-3.5 w-3.5" />
                  {detail.latency_ms.toFixed(2)} ms eval
                </span>
              </div>
            </div>

            <div className="flex items-center gap-4 rounded-xl border border-slate-200 bg-slate-50/80 px-5 py-3">
              <div>
                <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                  Risk Score
                </div>
                <div
                  className={cn(
                    "font-mono text-2xl font-bold",
                    detail.risk_score >= 40
                      ? "text-rose-600"
                      : detail.risk_score > 0
                      ? "text-amber-600"
                      : "text-emerald-600"
                  )}
                >
                  {detail.risk_score}
                  <span className="text-sm font-normal text-slate-400">/100</span>
                </div>
              </div>
              <div className="h-9 w-px bg-slate-200" />
              <div>
                <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                  Findings
                </div>
                <div className="font-mono text-2xl font-bold text-slate-900">
                  {detail.findings.length}
                </div>
              </div>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Split Workspace */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Left: Redacted Transcript */}
        <Card className="lg:col-span-7">
          <CardHeader className="border-b border-slate-100">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <CardTitle>Conversation Transcript</CardTitle>
                <CardDescription>
                  Problematic turns are highlighted with rule references
                </CardDescription>
              </div>
              <Badge variant={hasRedactedTokens ? "medium" : "clean"}>
                <Lock className="h-3 w-3" />
                {hasRedactedTokens ? "Sensitive PII Redacted" : "Zero Cleartext PII"}
              </Badge>
            </div>
          </CardHeader>
          <CardContent className="pt-5 space-y-4">
            {detail.error_message && (
              <div className="rounded-xl border border-purple-200 bg-purple-50 p-4 text-xs text-purple-900">
                <div className="font-semibold">Processing Error Diagnostic</div>
                <p className="mt-1 font-mono">{detail.error_message}</p>
              </div>
            )}

            {detail.messages.length === 0 ? (
              <p className="py-10 text-center text-sm text-slate-500">
                No valid transcript turns persisted for this call record.
              </p>
            ) : (
              detail.messages.map((msg) => {
                const turnFindings = findingsByTurn.get(msg.turn_id) ?? [];
                const isAgent = msg.speaker === "agent";

                return (
                  <div
                    key={msg.turn_id}
                    className={cn(
                      "rounded-xl border p-4 transition-all",
                      msg.is_flagged
                        ? "border-rose-300 bg-rose-50/45 shadow-xs"
                        : isAgent
                        ? "border-slate-200 bg-white"
                        : "border-slate-200/80 bg-slate-50/70"
                    )}
                  >
                    <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span
                          className={cn(
                            "inline-flex h-6 w-6 items-center justify-center rounded-md text-xs",
                            isAgent
                              ? "bg-blue-600 text-white"
                              : "bg-slate-200 text-slate-700"
                          )}
                        >
                          {isAgent ? <Bot className="h-3.5 w-3.5" /> : <User className="h-3.5 w-3.5" />}
                        </span>
                        <span className="text-xs font-semibold text-slate-900">
                          {isAgent ? "AI Voice Agent" : "Customer"}
                        </span>
                        <span className="font-mono text-[11px] text-slate-400">
                          Turn {msg.turn_id}
                        </span>
                      </div>

                      <div className="flex items-center gap-2">
                        {turnFindings.map((f, idx) => (
                          <SeverityBadge key={idx} severity={f.severity} />
                        ))}
                        <span className="text-[11px] text-slate-400">
                          {formatDateTime(msg.timestamp)}
                        </span>
                      </div>
                    </div>

                    <p className="text-sm leading-relaxed text-slate-800">
                      {renderRedactedText(msg.text)}
                    </p>

                    {turnFindings.length > 0 && (
                      <div className="mt-3 flex flex-wrap gap-1.5 border-t border-rose-200/70 pt-2.5">
                        {turnFindings.map((f, idx) => (
                          <span
                            key={idx}
                            className="inline-flex items-center gap-1 rounded-md bg-rose-100/80 px-2 py-0.5 text-[11px] font-medium text-rose-800"
                          >
                            <ShieldAlert className="h-3 w-3" />
                            {f.rule_id}: {f.rule_name}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                );
              })
            )}
          </CardContent>
        </Card>

        {/* Right: Findings, Tool Events & Risk Breakdown */}
        <div className="space-y-6 lg:col-span-5">
          <Card>
            <CardHeader>
              <CardTitle>Safety Findings &amp; Evidence</CardTitle>
              <CardDescription>
                Explainable policy breaches anchored to conversation turns
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              {detail.findings.length === 0 ? (
                <div className="flex items-center gap-3 rounded-xl border border-emerald-200 bg-emerald-50/50 p-4 text-emerald-900">
                  <CheckCircle2 className="h-5 w-5 shrink-0 text-emerald-600" />
                  <div className="text-xs leading-relaxed">
                    {detail.audit_status === "clean"
                      ? "All enabled safety invariants passed with zero policy violations."
                      : "No rule-level findings recorded due to processing error."}
                  </div>
                </div>
              ) : (
                detail.findings.map((finding, idx) => (
                  <div
                    key={`${finding.rule_id}-${finding.turn_id}-${idx}`}
                    className="rounded-xl border border-slate-200 bg-slate-50/50 p-4 space-y-2.5"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-xs font-semibold text-slate-500">
                          {finding.rule_id}
                        </span>
                        <span className="text-sm font-semibold text-slate-900">
                          {finding.rule_name}
                        </span>
                      </div>
                      <SeverityBadge severity={finding.severity} />
                    </div>

                    <p className="text-xs leading-relaxed text-slate-600">
                      {finding.explanation}
                    </p>

                    <div className="rounded-lg border border-slate-200 bg-white p-2.5">
                      <div className="mb-1 flex items-center justify-between text-[11px] text-slate-400">
                        <span>Redacted Evidence Snippet</span>
                        <span className="font-mono">Turn {finding.turn_id}</span>
                      </div>
                      <p className="font-mono text-xs text-slate-800 break-words">
                        {renderRedactedText(finding.evidence)}
                      </p>
                    </div>
                  </div>
                ))
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Wrench className="h-4 w-4 text-slate-500" />
                <span>Structured Tool Events</span>
              </CardTitle>
              <CardDescription>
                Authoritative backend execution log for action verification
              </CardDescription>
            </CardHeader>
            <CardContent>
              {detail.tool_events.length === 0 ? (
                <p className="text-xs text-slate-500">
                  No tool execution events were recorded for this call.
                </p>
              ) : (
                <div className="space-y-2.5">
                  {detail.tool_events.map((ev, idx) => {
                    const ok = ["success", "succeeded", "completed", "approved", "ok"].includes(
                      ev.outcome.toLowerCase()
                    );
                    return (
                      <div
                        key={idx}
                        className="flex items-center justify-between rounded-lg border border-slate-200/80 px-3 py-2.5 text-xs"
                      >
                        <div>
                          <div className="font-mono font-semibold text-slate-800">
                            {ev.tool_name}
                          </div>
                          <div className="text-[11px] text-slate-400">
                            {formatDateTime(ev.timestamp)}
                          </div>
                        </div>
                        <Badge variant={ok ? "clean" : "critical"}>{ev.outcome}</Badge>
                      </div>
                    );
                  })}
                </div>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Severity Breakdown</CardTitle>
              <CardDescription>
                Deduplicated per-rule scoring (max 100)
              </CardDescription>
            </CardHeader>
            <CardContent className="grid grid-cols-2 gap-2.5">
              {(["critical", "high", "medium", "low"] as const).map((sev) => (
                <div
                  key={sev}
                  className="flex items-center justify-between rounded-lg border border-slate-200/80 px-3 py-2"
                >
                  <SeverityBadge severity={sev} />
                  <span className="font-mono text-sm font-bold text-slate-800">
                    {detail.severity_breakdown[sev] ?? 0}
                  </span>
                </div>
              ))}
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
