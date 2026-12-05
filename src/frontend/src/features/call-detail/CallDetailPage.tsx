import React from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import {
  AlertOctagon,
  ArrowLeft,
  Bot,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  ChevronsLeft,
  ChevronsRight,
  Clock,
  Eye,
  Lock,
  PhoneForwarded,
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
import type {
  CallDetailResponse,
  CallTimelineResponse,
  FindingContextResponse,
  TimelineEventType,
} from "@/types/api";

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

type TimelineFilter = "all" | "customer_message" | "agent_message" | "tools" | "safety_finding";

export function CallDetailPage() {
  const { callId } = useParams<{ callId: string }>();
  const [searchParams] = useSearchParams();
  const runId = searchParams.get("run_id");
  const focusFindingParam = searchParams.get("finding_id");
  const navigate = useNavigate();

  const [detail, setDetail] = React.useState<CallDetailResponse | null>(null);
  const [timeline, setTimeline] = React.useState<CallTimelineResponse | null>(null);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);

  const [eventFilter, setEventFilter] = React.useState<TimelineFilter>("all");
  const [activeEventId, setActiveEventId] = React.useState<string | null>(null);
  const [expandedContext, setExpandedContext] = React.useState<FindingContextResponse | null>(
    null
  );
  const [loadingContext, setLoadingContext] = React.useState(false);
  const [incidentBusyId, setIncidentBusyId] = React.useState<number | null>(null);
  const [incidentNotice, setIncidentNotice] = React.useState<string | null>(null);

  const eventRefs = React.useRef<Record<string, HTMLDivElement | null>>({});

  React.useEffect(() => {
    if (!callId) return;
    let cancelled = false;
    setLoading(true);
    setError(null);
    Promise.all([
      apiClient.getCallDetail(callId, runId),
      apiClient.getCallTimeline(callId, runId),
    ])
      .then(([detailRes, timelineRes]) => {
        if (cancelled) return;
        setDetail(detailRes);
        setTimeline(timelineRes);
        if (focusFindingParam) {
          setActiveEventId(`finding-${focusFindingParam}`);
        } else {
          const firstFlagged = timelineRes.events.find((e) => e.is_flagged);
          setActiveEventId(
            firstFlagged?.event_id ?? timelineRes.events[0]?.event_id ?? null
          );
        }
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
  }, [callId, runId, focusFindingParam]);

  const jumpToEvent = React.useCallback((eventId: string) => {
    setActiveEventId(eventId);
    const el = eventRefs.current[eventId];
    if (el) {
      el.scrollIntoView({ behavior: "smooth", block: "center" });
    }
  }, []);

  const handleInspectFindingContext = async (findingId: number, turnId: string) => {
    if (!callId) return;
    jumpToEvent(`msg-${turnId}`);
    setLoadingContext(true);
    try {
      const ctx = await apiClient.getFindingContext(callId, findingId, runId);
      setExpandedContext(ctx);
    } catch {
      setExpandedContext(null);
    } finally {
      setLoadingContext(false);
    }
  };

  const handleOpenIncident = async (findingId: number) => {
    setIncidentBusyId(findingId);
    setIncidentNotice(null);
    try {
      const inc = await apiClient.createIncident(findingId);
      navigate(`/incidents?incident_id=${encodeURIComponent(inc.incident_id)}`);
    } catch {
      // If incident already exists for this finding, open the incident queue filtered to this call
      const existing = await apiClient.listIncidents({ call_id: callId ?? undefined });
      const match = existing.items.find((i) => i.finding_id === findingId);
      if (match) {
        navigate(`/incidents?incident_id=${encodeURIComponent(match.incident_id)}`);
      } else {
        setIncidentNotice("Unable to open incident for this finding.");
      }
    } finally {
      setIncidentBusyId(null);
    }
  };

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

  const allEvents = timeline?.events ?? [];
  const filteredEvents = allEvents.filter((ev) => {
    if (eventFilter === "all") return true;
    if (eventFilter === "tools") {
      return ev.event_type === "tool_event" || ev.event_type === "human_escalation";
    }
    return ev.event_type === eventFilter;
  });

  const activeIndex = filteredEvents.findIndex((e) => e.event_id === activeEventId);
  const flaggedEvents = allEvents.filter((e) => e.is_flagged);
  const hasRedactedTokens = detail.messages.some((m) =>
    /\[REDACTED_[A-Z]+\]/.test(m.text)
  );

  const stepTo = (idx: number) => {
    if (idx < 0 || idx >= filteredEvents.length) return;
    jumpToEvent(filteredEvents[idx].event_id);
  };

  const eventIcon = (etype: TimelineEventType) => {
    if (etype === "customer_message") return <User className="h-3.5 w-3.5" />;
    if (etype === "agent_message") return <Bot className="h-3.5 w-3.5" />;
    if (etype === "tool_event") return <Wrench className="h-3.5 w-3.5" />;
    if (etype === "human_escalation") return <PhoneForwarded className="h-3.5 w-3.5" />;
    return <ShieldAlert className="h-3.5 w-3.5" />;
  };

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
        {/* Left: Unified Chronological Replay Timeline */}
        <Card className="lg:col-span-7">
          <CardHeader className="border-b border-slate-100 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <CardTitle>Conversation Replay &amp; Investigation Timeline</CardTitle>
                <CardDescription>
                  Structured transcript, tool events, and findings in deterministic chronological order (non-audio)
                </CardDescription>
              </div>
              <Badge variant={hasRedactedTokens ? "medium" : "clean"}>
                <Lock className="h-3 w-3" />
                {hasRedactedTokens ? "Sensitive PII Redacted" : "Zero Cleartext PII"}
              </Badge>
            </div>

            {/* Filter & Stepper Controls */}
            <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
              <div className="flex flex-wrap gap-1.5">
                {(
                  [
                    ["all", `All (${allEvents.length})`],
                    ["customer_message", "Customer"],
                    ["agent_message", "Agent"],
                    ["tools", "Tools"],
                    ["safety_finding", "Findings"],
                  ] as const
                ).map(([key, label]) => (
                  <Button
                    key={key}
                    type="button"
                    size="sm"
                    variant={eventFilter === key ? "primary" : "outline"}
                    className="h-7 px-2.5 text-xs"
                    onClick={() => setEventFilter(key)}
                  >
                    {label}
                  </Button>
                ))}
              </div>

              <div className="flex items-center gap-1">
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  className="h-7 w-7 p-0"
                  title="First event"
                  disabled={filteredEvents.length === 0}
                  onClick={() => stepTo(0)}
                >
                  <ChevronsLeft className="h-3.5 w-3.5" />
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  className="h-7 w-7 p-0"
                  title="Previous event"
                  disabled={activeIndex <= 0}
                  onClick={() => stepTo(activeIndex - 1)}
                >
                  <ChevronLeft className="h-3.5 w-3.5" />
                </Button>
                <span className="px-1.5 font-mono text-[11px] text-slate-500">
                  {activeIndex >= 0 ? activeIndex + 1 : 0}/{filteredEvents.length}
                </span>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  className="h-7 w-7 p-0"
                  title="Next event"
                  disabled={activeIndex >= filteredEvents.length - 1}
                  onClick={() => stepTo(activeIndex + 1)}
                >
                  <ChevronRight className="h-3.5 w-3.5" />
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  className="h-7 w-7 p-0"
                  title="Last event"
                  disabled={filteredEvents.length === 0}
                  onClick={() => stepTo(filteredEvents.length - 1)}
                >
                  <ChevronsRight className="h-3.5 w-3.5" />
                </Button>
              </div>
            </div>

            {flaggedEvents.length > 0 && (
              <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                <span className="font-medium text-slate-500">Jump to flagged:</span>
                {flaggedEvents.map((fev) => (
                  <button
                    key={fev.event_id}
                    type="button"
                    onClick={() => {
                      setEventFilter("all");
                      jumpToEvent(fev.event_id);
                    }}
                    className="rounded-md border border-rose-200 bg-rose-50 px-2 py-0.5 font-mono text-rose-700 hover:bg-rose-100"
                  >
                    #{fev.sequence} {fev.rule_id ?? fev.title}
                  </button>
                ))}
              </div>
            )}
          </CardHeader>

          <CardContent className="pt-5 space-y-3">
            {detail.error_message && (
              <div className="rounded-xl border border-purple-200 bg-purple-50 p-4 text-xs text-purple-900">
                <div className="font-semibold">Processing Error Diagnostic</div>
                <p className="mt-1 font-mono">{detail.error_message}</p>
              </div>
            )}

            {filteredEvents.length === 0 ? (
              <p className="py-10 text-center text-sm text-slate-500">
                No timeline events match the selected filter.
              </p>
            ) : (
              filteredEvents.map((ev) => {
                const isSelected = activeEventId === ev.event_id;
                const isFinding = ev.event_type === "safety_finding";
                const isTool =
                  ev.event_type === "tool_event" || ev.event_type === "human_escalation";
                const isAgent = ev.event_type === "agent_message";

                return (
                  <div
                    key={ev.event_id}
                    ref={(el) => {
                      eventRefs.current[ev.event_id] = el;
                    }}
                    onClick={() => setActiveEventId(ev.event_id)}
                    className={cn(
                      "rounded-xl border p-4 transition-all cursor-pointer",
                      isSelected ? "ring-2 ring-blue-500/30" : "",
                      isFinding
                        ? "border-rose-300 bg-rose-50/60"
                        : isTool
                        ? "border-indigo-200 bg-indigo-50/40"
                        : ev.is_flagged
                        ? "border-rose-300 bg-rose-50/40"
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
                            isFinding
                              ? "bg-rose-600 text-white"
                              : isTool
                              ? "bg-indigo-600 text-white"
                              : isAgent
                              ? "bg-blue-600 text-white"
                              : "bg-slate-200 text-slate-700"
                          )}
                        >
                          {eventIcon(ev.event_type)}
                        </span>
                        <span className="text-xs font-semibold text-slate-900">
                          {ev.actor}
                        </span>
                        <span className="font-mono text-[11px] text-slate-400">
                          #{ev.sequence} · {ev.title}
                        </span>
                      </div>

                      <div className="flex items-center gap-2">
                        {ev.severity && <SeverityBadge severity={ev.severity} />}
                        {ev.tool_outcome && (
                          <Badge
                            variant={
                              ["success", "succeeded", "completed", "approved", "ok"].includes(
                                ev.tool_outcome.toLowerCase()
                              )
                                ? "clean"
                                : "critical"
                            }
                          >
                            {ev.tool_outcome}
                          </Badge>
                        )}
                        <span className="text-[11px] text-slate-400">
                          {ev.timestamp ? formatDateTime(ev.timestamp) : "No timestamp"}
                        </span>
                      </div>
                    </div>

                    <p className="text-sm leading-relaxed text-slate-800">
                      {renderRedactedText(ev.content)}
                    </p>
                  </div>
                );
              })
            )}
          </CardContent>
        </Card>

        {/* Right: Findings, Context Explorer, Tool Events & Risk Breakdown */}
        <div className="space-y-6 lg:col-span-5">
          <Card>
            <CardHeader>
              <CardTitle>Safety Findings &amp; Evidence</CardTitle>
              <CardDescription>
                Select any finding to highlight its turn and inspect surrounding context
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              {incidentNotice && (
                <p className="text-xs text-rose-600">{incidentNotice}</p>
              )}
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

                    <div className="flex flex-wrap gap-2 pt-1">
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        className="h-7 text-xs"
                        onClick={() => {
                          setEventFilter("all");
                          if (finding.finding_id) {
                            void handleInspectFindingContext(
                              finding.finding_id,
                              finding.turn_id
                            );
                          } else {
                            jumpToEvent(`msg-${finding.turn_id}`);
                          }
                        }}
                      >
                        <Eye className="h-3 w-3" />
                        Inspect Turn &amp; Context
                      </Button>
                      {finding.finding_id && (
                        <Button
                          type="button"
                          size="sm"
                          variant="subtle"
                          className="h-7 text-xs"
                          disabled={incidentBusyId === finding.finding_id}
                          onClick={() => void handleOpenIncident(finding.finding_id!)}
                        >
                          {incidentBusyId === finding.finding_id
                            ? "Opening..."
                            : "Review Incident"}
                        </Button>
                      )}
                    </div>
                  </div>
                ))
              )}
            </CardContent>
          </Card>

          {(loadingContext || expandedContext) && (
            <Card className="border-blue-200 bg-blue-50/30">
              <CardHeader>
                <CardTitle className="text-sm">
                  Surrounding Context — {expandedContext?.finding.rule_id ?? "Loading..."}
                </CardTitle>
                <CardDescription>
                  Redacted turns immediately preceding and following Turn{" "}
                  {expandedContext?.finding.turn_id}
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-2 text-xs">
                {loadingContext ? (
                  <Skeleton className="h-24" />
                ) : (
                  expandedContext && (
                    <>
                      {expandedContext.preceding_turns.map((t) => (
                        <div key={`pre-${t.turn_id}`} className="rounded-lg bg-white/80 p-2.5 border border-slate-200">
                          <div className="font-mono text-[10px] text-slate-400">
                            Preceding · Turn {t.turn_id} ({t.speaker})
                          </div>
                          <div className="text-slate-700">{renderRedactedText(t.text)}</div>
                        </div>
                      ))}
                      {expandedContext.target_turn && (
                        <div className="rounded-lg bg-rose-50 p-2.5 border border-rose-300">
                          <div className="font-mono text-[10px] font-semibold text-rose-700">
                            Flagged Target · Turn {expandedContext.target_turn.turn_id} (
                            {expandedContext.target_turn.speaker})
                          </div>
                          <div className="text-slate-900">
                            {renderRedactedText(expandedContext.target_turn.text)}
                          </div>
                        </div>
                      )}
                      {expandedContext.following_turns.map((t) => (
                        <div key={`fol-${t.turn_id}`} className="rounded-lg bg-white/80 p-2.5 border border-slate-200">
                          <div className="font-mono text-[10px] text-slate-400">
                            Following · Turn {t.turn_id} ({t.speaker})
                          </div>
                          <div className="text-slate-700">{renderRedactedText(t.text)}</div>
                        </div>
                      ))}
                    </>
                  )
                )}
              </CardContent>
            </Card>
          )}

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
              <CardDescription>Deduplicated per-rule scoring (max 100)</CardDescription>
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
