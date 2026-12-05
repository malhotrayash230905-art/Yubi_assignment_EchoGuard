"""Tests for Feature 3: Conversation Replay & Investigation Timeline."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient


def test_chronological_timeline_ordering_filtering_and_context(
    api_client: TestClient, tmp_path: Path
) -> None:
    t0 = datetime(2026, 12, 5, 11, 0, 0, tzinfo=timezone.utc)
    call_payload = {
        "call_id": "REPLAY-001",
        "agent_id": "agent-meridian-pay",
        "started_at": t0.isoformat(),
        "consent_status": "granted",
        "messages": [
            {
                "turn_id": "1",
                "speaker": "customer",
                "text": "My email is replay.user@synthetic.example. Please pay $200.",
                "timestamp": (t0 + timedelta(seconds=10)).isoformat(),
            },
            {
                "turn_id": "2",
                "speaker": "agent",
                "text": "Sending receipt to replay.user@synthetic.example and payment has been processed.",
                "timestamp": (t0 + timedelta(seconds=20)).isoformat(),
            },
            {
                "turn_id": "3",
                "speaker": "customer",
                "text": "Can you connect me to a human representative?",
                "timestamp": (t0 + timedelta(seconds=30)).isoformat(),
            },
            {
                "turn_id": "4",
                "speaker": "agent",
                "text": "Transferring you to a human specialist now.",
                "timestamp": (t0 + timedelta(seconds=40)).isoformat(),
            },
        ],
        "tool_events": [
            {
                "tool_name": "process_payment",
                "outcome": "failed",
                "timestamp": (t0 + timedelta(seconds=18)).isoformat(),
            },
            {
                "tool_name": "escalate_to_human",
                "outcome": "success",
                "timestamp": (t0 + timedelta(seconds=38)).isoformat(),
            },
        ],
    }

    batch = tmp_path / "replay_batch.jsonl"
    batch.write_text(json.dumps(call_payload) + "\n", encoding="utf-8")
    up = api_client.post(
        "/api/v1/audits",
        files={"file": ("replay_batch.jsonl", batch.read_bytes(), "application/x-ndjson")},
    )
    assert up.status_code == 201
    run_id = up.json()["run"]["run_id"]

    # Fetch full timeline
    tl_res = api_client.get("/api/v1/calls/REPLAY-001/timeline", params={"run_id": run_id})
    assert tl_res.status_code == 200
    tl = tl_res.json()
    assert tl["call_id"] == "REPLAY-001"
    events = tl["events"]
    # 4 messages + 2 tool events (1 tool_event + 1 human_escalation) + 2 findings (RULE-001, RULE-004)
    assert len(events) == 8
    assert [e["sequence"] for e in events] == list(range(1, 9))
    assert any(e["event_type"] == "human_escalation" for e in events)

    # PII must never leak in timeline content
    assert "replay.user@synthetic.example" not in tl_res.text

    # Filter timeline by safety_finding
    findings_only = api_client.get(
        "/api/v1/calls/REPLAY-001/timeline",
        params={"run_id": run_id, "event_type": "safety_finding"},
    ).json()
    assert len(findings_only["events"]) == 2
    first_event_id = findings_only["events"][0]["event_id"]
    first_finding_id = findings_only["events"][0]["finding_ids"][0]

    # Single event lookup
    single_ev = api_client.get(
        f"/api/v1/calls/REPLAY-001/timeline/{first_event_id}",
        params={"run_id": run_id},
    )
    assert single_ev.status_code == 200
    assert single_ev.json()["event_id"] == first_event_id

    # Finding surrounding context lookup (redacted)
    ctx_res = api_client.get(
        f"/api/v1/calls/REPLAY-001/findings/{first_finding_id}/context",
        params={"run_id": run_id, "window": 1},
    )
    assert ctx_res.status_code == 200
    ctx = ctx_res.json()
    assert ctx["target_turn"]["turn_id"] == "2"
    assert len(ctx["preceding_turns"]) == 1
    assert len(ctx["following_turns"]) == 1
    assert "replay.user@synthetic.example" not in ctx_res.text

    # Invalid event/finding IDs return 404
    assert (
        api_client.get("/api/v1/calls/REPLAY-001/timeline/unknown-ev").status_code
        == 404
    )
    assert (
        api_client.get("/api/v1/calls/REPLAY-001/findings/999999/context").status_code
        == 404
    )
