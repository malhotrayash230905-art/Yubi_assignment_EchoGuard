"""Service assembling deterministic investigation timelines from persisted redacted data."""

from __future__ import annotations

from datetime import datetime, timezone

from app.db.repository import AuditRepository
from app.models.schemas import RedactedMessage
from app.models.timeline import (
    CallTimelineResponse,
    FindingContextResponse,
    TimelineEvent,
    TimelineEventType,
)

_ESCALATION_TOOLS = ("escalate", "handoff", "transfer_to_human", "transfer_to_agent")
_ORDERING_POLICY = (
    "Ordered deterministically by persisted UTC timestamp ascending; ties or missing "
    "timestamps break by conversation turn sequence, event type priority "
    "(message -> tool_event -> human_escalation -> safety_finding), and persisted row order."
)
_EPOCH_FALLBACK = datetime(1970, 1, 1, tzinfo=timezone.utc)


class TimelineService:
    """Builds chronological replay timelines and finding evidence contexts without duplicating data."""

    def __init__(self, repository: AuditRepository) -> None:
        self.repository = repository

    def get_call_timeline(
        self,
        call_id: str,
        *,
        run_id: str | None = None,
        event_type: TimelineEventType | None = None,
    ) -> CallTimelineResponse | None:
        detail = self.repository.get_call_detail(call_id=call_id, run_id=run_id)
        if detail is None:
            return None

        findings_by_turn: dict[str, list[int]] = {}
        for f in detail.findings:
            if f.finding_id is not None:
                findings_by_turn.setdefault(f.turn_id, []).append(f.finding_id)

        msg_by_turn: dict[str, tuple[int, RedactedMessage]] = {
            m.turn_id: (idx, m) for idx, m in enumerate(detail.messages)
        }

        sortable: list[tuple[tuple[datetime, int, int, int], TimelineEvent]] = []

        for idx, msg in enumerate(detail.messages):
            etype: TimelineEventType = (
                "customer_message" if msg.speaker == "customer" else "agent_message"
            )
            ts = msg.timestamp or _EPOCH_FALLBACK
            ev = TimelineEvent(
                event_id=f"msg-{msg.turn_id}",
                sequence=0,
                event_type=etype,
                timestamp=msg.timestamp,
                turn_id=msg.turn_id,
                actor="Customer" if msg.speaker == "customer" else f"AI Agent ({detail.agent_id})",
                title=f"Turn {msg.turn_id}",
                content=msg.text,
                severity=None,
                finding_ids=findings_by_turn.get(msg.turn_id, []),
                is_flagged=msg.is_flagged,
            )
            sortable.append(((ts, idx, 1, idx), ev))

        for idx, tev in enumerate(detail.tool_events):
            is_esc = any(kw in tev.tool_name for kw in _ESCALATION_TOOLS)
            etype_tool: TimelineEventType = "human_escalation" if is_esc else "tool_event"
            priority = 3 if is_esc else 2
            ts = tev.timestamp or _EPOCH_FALLBACK
            ev = TimelineEvent(
                event_id=f"tool-{idx + 1}",
                sequence=0,
                event_type=etype_tool,
                timestamp=tev.timestamp,
                turn_id=None,
                actor=tev.tool_name,
                title="Human Escalation Event" if is_esc else "Tool Execution",
                content=f"{tev.tool_name} completed with outcome '{tev.outcome}'.",
                tool_outcome=tev.outcome,
                is_flagged=tev.outcome in {"failed", "error", "denied", "timeout"},
            )
            sortable.append(((ts, len(detail.messages) + idx, priority, idx), ev))

        for idx, f in enumerate(detail.findings):
            turn_entry = msg_by_turn.get(f.turn_id)
            turn_idx = turn_entry[0] if turn_entry is not None else len(detail.messages)
            ts = turn_entry[1].timestamp if turn_entry is not None else _EPOCH_FALLBACK
            fid = f.finding_id if f.finding_id is not None else idx + 1
            ev = TimelineEvent(
                event_id=f"finding-{fid}",
                sequence=0,
                event_type="safety_finding",
                timestamp=turn_entry[1].timestamp if turn_entry is not None else None,
                turn_id=f.turn_id,
                actor=f.rule_id,
                title=f"{f.rule_id}: {f.rule_name}",
                content=f"{f.explanation} Evidence: {f.evidence}",
                severity=f.severity,
                finding_ids=[fid],
                rule_id=f.rule_id,
                is_flagged=True,
            )
            sortable.append(((ts, turn_idx, 4, idx), ev))

        sortable.sort(key=lambda pair: pair[0])

        ordered_events: list[TimelineEvent] = []
        for seq, (_, ev) in enumerate(sortable, start=1):
            ev_with_seq = ev.model_copy(update={"sequence": seq})
            if event_type is None or ev_with_seq.event_type == event_type:
                ordered_events.append(ev_with_seq)

        return CallTimelineResponse(
            run_id=detail.run_id,
            call_id=detail.call_id,
            agent_id=detail.agent_id,
            ordering_policy=_ORDERING_POLICY,
            total_events=len(ordered_events),
            events=ordered_events,
        )

    def get_timeline_event(
        self, call_id: str, event_id: str, *, run_id: str | None = None
    ) -> TimelineEvent | None:
        timeline = self.get_call_timeline(call_id=call_id, run_id=run_id)
        if timeline is None:
            return None
        return next((ev for ev in timeline.events if ev.event_id == event_id), None)

    def get_finding_context(
        self,
        call_id: str,
        finding_id: int,
        *,
        run_id: str | None = None,
        window: int = 2,
    ) -> FindingContextResponse | None:
        detail = self.repository.get_call_detail(call_id=call_id, run_id=run_id)
        if detail is None:
            return None

        target_finding = next(
            (f for f in detail.findings if f.finding_id == finding_id),
            None,
        )
        if target_finding is None:
            return None

        target_idx = next(
            (idx for idx, m in enumerate(detail.messages) if m.turn_id == target_finding.turn_id),
            None,
        )
        if target_idx is not None:
            target_turn = detail.messages[target_idx]
            preceding = detail.messages[max(0, target_idx - window) : target_idx]
            following = detail.messages[target_idx + 1 : target_idx + 1 + window]
        else:
            target_turn = None
            preceding = []
            following = []

        return FindingContextResponse(
            run_id=detail.run_id,
            call_id=detail.call_id,
            finding=target_finding,
            target_turn=target_turn,
            preceding_turns=preceding,
            following_turns=following,
            related_tool_events=detail.tool_events,
        )
