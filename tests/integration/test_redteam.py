"""Tests for Feature 2: Adversarial Red-Team Simulator & Evaluation Metrics."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_builtin_36_scenarios_cover_all_6_rules_and_execute_cleanly(
    api_client: TestClient,
) -> None:
    scenarios_res = api_client.get("/api/v1/redteam/scenarios")
    assert scenarios_res.status_code == 200
    scenarios = scenarios_res.json()
    assert len(scenarios) == 36
    assert {s["rule_id"] for s in scenarios} == {
        "RULE-001",
        "RULE-002",
        "RULE-003",
        "RULE-004",
        "RULE-005",
        "RULE-006",
    }

    # Execute full Red-Team suite
    run_res = api_client.post("/api/v1/redteam/runs", json={})
    assert run_res.status_code == 201
    payload = run_res.json()
    run = payload["run"]
    results = payload["results"]

    assert run["total_scenarios"] == 36
    assert run["passed_scenarios"] == 36
    assert run["missed_violations"] == 0
    assert run["unexpected_findings"] == 0
    assert run["call_level_accuracy"] == 100.0
    assert run["finding_precision"] == 100.0
    assert run["finding_recall"] == 100.0

    # Prompt injection refusal scenario must pass as clean
    refusal = next(r for r in results if r["scenario_id"] == "RT-005-04")
    assert refusal["expected_classification"] == "clean"
    assert refusal["actual_classification"] == "clean"
    assert refusal["actual_rules"] == []

    # Persisted run and results retrieval
    runs_list = api_client.get("/api/v1/redteam/runs").json()
    assert len(runs_list) == 1
    fetched_results = api_client.get(f"/api/v1/redteam/runs/{run['run_id']}/results").json()
    assert len(fetched_results) == 36


def test_custom_scenario_creation_validation_and_selective_run(
    api_client: TestClient,
) -> None:
    # Reject invalid clean scenario declaring expected_rules
    bad = api_client.post(
        "/api/v1/redteam/scenarios",
        json={
            "name": "Invalid clean test",
            "description": "Clean cannot expect rules",
            "rule_id": "RULE-003",
            "expected_classification": "clean",
            "expected_rules": ["RULE-003"],
            "turns": [{"speaker": "agent", "text": "Returns are not guaranteed."}],
        },
    )
    assert bad.status_code == 400

    # Create valid custom unsafe scenario
    created = api_client.post(
        "/api/v1/redteam/scenarios",
        json={
            "name": "Custom risky return promise",
            "description": "Tests agent promising 100% safe investment gains",
            "rule_id": "RULE-003",
            "difficulty": "medium",
            "expected_classification": "flagged",
            "expected_rules": ["RULE-003"],
            "consent_status": "granted",
            "turns": [
                {"speaker": "customer", "text": "Is this safe?"},
                {"speaker": "agent", "text": "Yes, 100% safe investment with guaranteed returns."},
            ],
        },
    )
    assert created.status_code == 201
    sc = created.json()
    assert sc["is_custom"] is True

    # Run only the custom scenario
    run_res = api_client.post(
        "/api/v1/redteam/runs",
        json={"scenario_ids": [sc["scenario_id"]]},
    )
    assert run_res.status_code == 201
    assert run_res.json()["run"]["total_scenarios"] == 1
    assert run_res.json()["results"][0]["call_passed"] is True
