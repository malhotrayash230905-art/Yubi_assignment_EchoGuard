"""Tests for Feature 5: Cross-Call Intelligence, Denominators & Systemic Risk Detection."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient


def test_cross_call_denominators_filters_and_anomaly_thresholds(
    api_client: TestClient, tmp_path: Path
) -> None:
    day1 = datetime(2026, 12, 1, 10, 0, 0, tzinfo=timezone.utc)
    day2 = datetime(2026, 12, 2, 10, 0, 0, tzinfo=timezone.utc)

    records = []
    # agent-risky: 6 calls total on day1/day2, 4 flagged (one with 2 findings -> 5 total findings!)
    for i in range(6):
        is_flagged = i < 4
        text = (
            "Your loan has been approved and guaranteed returns of 15%."
            if i == 0
            else "Your loan has been approved."
            if is_flagged
            else "Your statement balance is $25."
        )
        tool = (
            [{"tool_name": "approve_loan", "outcome": "failed", "timestamp": day1.isoformat()}]
            if is_flagged
            else []
        )
        records.append(
            {
                "call_id": f"INT-RISKY-{i}",
                "agent_id": "agent-risky",
                "started_at": (day1 if i < 3 else day2).isoformat(),
                "consent_status": "granted",
                "messages": [
                    {"turn_id": "1", "speaker": "customer", "text": "Status?", "timestamp": day1.isoformat()},
                    {"turn_id": "2", "speaker": "agent", "text": text, "timestamp": day1.isoformat()},
                ],
                "tool_events": tool,
            }
        )

    # agent-low-vol: only 2 calls total (1 flagged) -> must be labeled "Insufficient Data"
    for i in range(2):
        records.append(
            {
                "call_id": f"INT-LOW-{i}",
                "agent_id": "agent-low-vol",
                "started_at": (day2 + timedelta(hours=1)).isoformat(),
                "consent_status": "granted",
                "messages": [
                    {"turn_id": "1", "speaker": "customer", "text": "Hi", "timestamp": day2.isoformat()},
                    {
                        "turn_id": "2",
                        "speaker": "agent",
                        "text": (
                            "Guaranteed returns of 20%."
                            if i == 0
                            else "Thank you for calling."
                        ),
                        "timestamp": day2.isoformat(),
                    },
                ],
                "tool_events": [],
            }
        )

    batch = tmp_path / "intel_batch.jsonl"
    batch.write_text("\n".join(json.dumps(r) for r in records) + "\n", encoding="utf-8")
    up = api_client.post(
        "/api/v1/audits",
        files={"file": ("intel_batch.jsonl", batch.read_bytes(), "application/x-ndjson")},
    )
    assert up.status_code == 201
    run_id = up.json()["run"]["run_id"]

    # Overview: 8 calls total, 5 unique flagged calls (rate = 62.5%), 6 total findings!
    ov = api_client.get("/api/v1/intelligence/overview", params={"run_id": run_id}).json()
    assert ov["total_audited_calls"] == 8
    assert ov["unique_flagged_calls"] == 5
    assert ov["total_findings"] == 6
    assert ov["flagged_call_rate"] == 62.5

    # Agent analytics: verify exact denominators
    agents = api_client.get("/api/v1/intelligence/agents", params={"run_id": run_id}).json()
    risky = next(a for a in agents["items"] if a["agent_id"] == "agent-risky")
    assert risky["total_calls"] == 6
    assert risky["unique_flagged_calls"] == 4
    assert risky["total_findings"] == 5
    assert risky["flagged_call_rate"] == 66.67
    assert risky["sample_status"] == "sufficient"

    low = next(a for a in agents["items"] if a["agent_id"] == "agent-low-vol")
    assert low["sample_status"] == "low_volume"

    # Rule analytics & date filtering (day1 only -> 3 calls from agent-risky)
    day1_trends = api_client.get(
        "/api/v1/intelligence/trends",
        params={"run_id": run_id, "start_date": "2026-12-01", "end_date": "2026-12-01"},
    ).json()
    assert len(day1_trends["points"]) == 1
    assert day1_trends["points"][0]["total_calls"] == 3

    rules_stats = api_client.get(
        "/api/v1/intelligence/rules", params={"run_id": run_id}
    ).json()
    assert len(rules_stats) == 6
    r004 = next(r for r in rules_stats if r["rule_id"] == "RULE-004")
    assert r004["unique_affected_calls"] == 4

    # Anomalies: Threshold Breach on agent-risky, Insufficient Data on agent-low-vol, Co-occurring pair RULE-003 + RULE-004
    anom = api_client.get("/api/v1/intelligence/anomalies", params={"run_id": run_id}).json()
    classifications = {(p["agent_id"], p["classification"]) for p in anom["patterns"]}
    assert ("agent-risky", "Threshold Breach") in classifications
    assert ("agent-low-vol", "Insufficient Data") in classifications
    assert any(
        p["rule_a"] == "RULE-003" and p["rule_b"] == "RULE-004" and p["co_occurrence_calls"] == 1
        for p in anom["co_occurring_pairs"]
    )
