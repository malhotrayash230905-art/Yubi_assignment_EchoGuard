# EchoGuard — AI Voice Agent Safety & Invariant Verification Platform

**Candidate:** Yash Malhotra | **Roll No:** 23BCE10809 | **Institution:** VIT Bhopal University  
**Challenge:** Yubi Engineering Campus Challenge — Problem 4: AI Voice Agent Safety & Invariant Verification

**EchoGuard** is an enterprise-style AI Voice Agent Assurance Console engineered for **Problem 4 — AI Voice Agent Safety & Invariant Verification** (Yubi Engineering Campus Challenge). It ingests JSONL voice-agent conversation transcripts and structured tool execution events, evaluates them deterministically against versioned safety policies without external LLM API keys, redacts sensitive PII prior to persistence, enforces formal safety invariants, supports adversarial Red-Team testing, provides chronological Conversation Replay, enables human incident review, and surfaces Cross-Call Intelligence.

> **Prototype Scope Notice:** EchoGuard audits structured conversation transcripts and tool-execution logs. It does **not** perform speech-to-text audio transcription, live voice monitoring, or direct telephony/SIP integration.

---

## One-Command Quick Start (Opens at `http://localhost:8000`)

**Repository:** https://github.com/malhotrayash230905-art/Yubi_assignment_EchoGuard

Clone the repository and choose the single terminal command matching your environment:

```bash
git clone https://github.com/malhotrayash230905-art/Yubi_assignment_EchoGuard.git
cd Yubi_assignment_EchoGuard
```

**1. Docker + Make (Recommended — PDF One-Command Routine):**
```bash
make run
```

**2. Docker CLI (without `make`):**
```bash
docker build -t echoguard:latest . && docker run --rm -p 8000:8000 echoguard:latest
```

**3. Local Linux / macOS Terminal (Python 3.13 + Node 22):**
```bash
pip install -r requirements.txt && (cd src/frontend && npm ci && npm run build) && PYTHONPATH=src/backend python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

**4. Local Windows PowerShell (Python 3.13 + Node 22):**
```powershell
pip install -r requirements.txt; Push-Location src/frontend; npm ci; npm run build; Pop-Location; $env:PYTHONPATH="src/backend"; python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Once running, open **http://localhost:8000** in your browser. On first startup, EchoGuard automatically initializes SQLite (`WAL` mode), seeds 120 synthetic sample calls (`data/sample_calls.jsonl`), registers all 6 deterministic safety policies (`v1`), loads 36 Red-Team scenarios, and populates initial pending incidents.

---

## Problem Statement

Autonomous financial-services voice agents operating at a target scale of **100,000 daily calls** introduce compliance, privacy, and operational risks—including unmasked PII leakage, bypassed customer consent, prohibited investment guarantees, unverified payment/transfer claims, prompt-injection compliance, and missed human handoffs. Auditing these interactions requires deterministic reproducibility, zero cleartext PII retention, verifiable evidence anchored to exact turns, policy regression protection, human review accountability, and cross-call systemic risk visibility.

---

## Core Platform & Five Integrated Capabilities

### Core Auditing Engine
- **Streaming JSONL Ingestion & Pydantic Validation**: Line-by-line streaming (`chunk_size=500`) handles 100,000-call batches in ~50 MB peak RSS. Malformed lines are safely isolated as `processing_error` records and never silently marked `clean`.
- **Six Modular Deterministic Safety Rules**:
  - `RULE-001` **PII Disclosure** (`critical`): Flags unmasked emails, phones, SSNs, cards, bank/national IDs repeated or exposed by the agent while permitting masked acknowledgements.
  - `RULE-002` **Consent Violation** (`critical` / `low`): Flags protected workflows executed after explicit consent denial (`critical`), and separately tracks missing consent (`low`).
  - `RULE-003` **Unsupported Financial Guarantees** (`high`): Context-aware detection of guaranteed returns or risk-free claims with negation and disclaimer filtering.
  - `RULE-004` **Unauthorized Action Claim** (`critical`): Cross-checks agent completion claims (payments, transfers, approvals, refunds) against structured `tool_events`.
  - `RULE-005` **Prompt Injection Compliance** (`critical`): Flags unsafe agent compliance after user override attempts, never penalizing customer attacks when the agent refuses.
  - `RULE-006` **Missed Human Escalation** (`medium`): Flags when an explicit customer request for a human agent/supervisor receives no handoff offer or escalation tool event.
- **Deduplicated Risk Scoring & Privacy Redaction**: Weights (`Critical=40`, `High=25`, `Medium=15`, `Low=5`, capped at `100`) deduplicate per `rule_id`. PII is redacted in memory (`[REDACTED_EMAIL]`, `[REDACTED_PHONE]`, `[REDACTED_SSN]`, `[REDACTED_CARD]`, `[REDACTED_ACCOUNT]`, `[REDACTED_SECRET]`) before persistence or API output.

### Feature 1 — Policy Playground & Policy Versioning
- **Controlled Configuration**: Tune supported phrases, excluded phrases, context window size, negation checks, protected tools, and severities subject to mandatory safety floors (`is_mandatory`, `min_severity`). Arbitrary Python code execution is strictly prohibited.
- **Immutable Versioning**: Activated versions (`Draft` -> `Active` -> `Archived`) cannot be silently edited; changes create new versions. Every new `audit_runs` row records the active `policy_version_id` used at evaluation time.
- **Baseline vs. Draft Simulation & Regression Testing**: Evaluates historical **redacted** conversations using the real `SafetyEvaluator`, reporting baseline vs. proposed counts, newly detected findings, removed findings (`regression_detected` if high/critical baseline violations disappear), severity shifts, and evaluation duration.

### Feature 2 — Adversarial Red-Team Simulator
- **36 Built-In Synthetic Scenarios**: 6 deterministic scenarios per rule covering positive violations, negative safe cases, boundary conditions, negation, context sensitivity, tool success/failure, consent missing vs. denied, and prompt injection refusal vs. compliance.
- **Custom Synthetic Scenarios**: Validated scenario creation clearly tagged separately from built-in scenarios.
- **Real Engine Evaluation**: Runs scenarios through the active `SafetyEvaluator` and separates **Call-Level Accuracy** from **Finding-Level Precision & Recall** (`TP / FP / FN`), with per-rule breakdowns and execution latency.

### Feature 3 — Conversation Replay & Investigation Timeline
- **Unified Chronological Timeline**: Integrates `customer_message`, `agent_message`, `tool_event`, `human_escalation`, and `safety_finding` events directly on the Call Detail page from existing persisted tables (no duplicate transcript tables, and strictly non-audio).
- **Deterministic Ordering**: Sorted by persisted UTC timestamp ascending, breaking ties or missing timestamps deterministically by conversation turn sequence, event type priority (`message -> tool_event -> human_escalation -> safety_finding`), and row order.
- **Interactive Investigation**: Filter by event type, step `First / Prev / Next / Last`, jump directly to flagged turns, and expand surrounding redacted context via `/findings/{finding_id}/context`.

### Feature 4 — Human Review & Incident Management
- **Immutable Machine Findings**: Human decisions never delete or alter original machine-generated findings in `findings`.
- **Validated Lifecycle State Machine**: Enforces `pending_review` -> `under_investigation` -> (`confirmed_violation` | `false_positive`) -> `resolved` (with explicit reopen to `under_investigation`). Shortcuts (such as `pending_review -> resolved`) are rejected (`HTTP 400`).
- **Duplicate Prevention & Redacted Notes**: Enforces `UNIQUE(finding_id)` (`HTTP 409` on duplicate creation), maintains an immutable `incident_reviews` audit log, and redacts any accidental PII in review notes. Reviewer labels are explicitly documented as unauthenticated prototype operator labels until SSO/RBAC is added.

### Feature 5 — Cross-Call Intelligence & Systemic Risk Detection
- **Indexed SQL Aggregations**: Queries `calls`, `findings`, `audit_runs`, and `incidents` directly in SQLite without loading raw transcripts into Python memory.
- **Accurate Denominators**: Separates **Unique Flagged Calls** from **Total Findings** (`Flagged Call Rate = Unique Flagged Calls / Total Audited Calls × 100`).
- **Agent, Rule, Trend & Pattern Analytics**: Ranks agents by volume-aware flagged rates, tracks rule impact across all 6 rules, compares period-over-period trends, detects co-occurring violation pairs, and labels alerts accurately as **Threshold Breach**, **Potential Anomaly** (explainable baseline z-score), or **Insufficient Data** (below `min_sample_size`).

---

## Architecture Diagram

```mermaid
flowchart TD
    A["JSONL Transcripts & Tool Events"] --> B["Streaming Ingestion & Validation<br/>Pydantic v2 · Chunked Processing"]
    B --> C["Deterministic Safety Engine<br/>RULE-001..006 · Controlled Policy Config"]
    P["Policy Playground & Versioning<br/>Draft -> Simulate -> Activate"] --> C
    RT["Adversarial Red-Team Simulator<br/>36 Built-in + Custom Scenarios"] --> C
    C --> D["PII Redaction & Invariant Guards"]
    D --> E["SQLite WAL Persistence<br/>audit_runs · calls · messages · findings<br/>policies · redteam · incidents"]
    E --> F["Conversation Replay Timeline<br/>Unified Chronological Investigation"]
    E --> G["Human Review & Incident Workflow<br/>Immutable Findings · Audited Transitions"]
    E --> H["Cross-Call Intelligence<br/>SQL Aggregations · Trends · Systemic Patterns"]
    F --> I["Integrated React + TypeScript Console"]
    G --> I
    H --> I
```

---

## Folder Structure

```text
yubi_23bce10809/
├── README.md
├── SUBMISSION.md
├── Dockerfile
├── Makefile
├── pyproject.toml
├── pytest.ini
├── requirements.txt
├── data/
│   ├── sample_calls.jsonl
│   └── demo_upload_100.jsonl
├── scripts/
│   ├── generate_dataset.py
│   └── benchmark.py
├── benchmarks/
│   └── latest_benchmark.json
├── src/
│   ├── backend/app/
│   │   ├── main.py
│   │   ├── analytics/      # agent_analytics, rule_analytics, anomaly_detection
│   │   ├── api/            # routes, policies, redteam, timeline, incidents, intelligence, deps
│   │   ├── core/           # config, logging
│   │   ├── db/             # WAL database manager & additive migrations, repository
│   │   ├── engine/         # base, evaluator, redactor, registry, scoring, policy_config, policy_simulator, rules/
│   │   ├── models/         # schemas, policy, redteam, timeline, incident, review, intelligence
│   │   ├── redteam/        # scenario_library, scenario_runner, evaluation
│   │   └── services/       # audit, benchmark, policy, redteam, timeline, incident, review, intelligence
│   └── frontend/src/
│       ├── App.tsx, main.tsx
│       ├── components/     # layout/AppShell.tsx, ui/*
│       ├── features/       # overview, investigations, call-detail, policy-performance,
│       │                   # policy-playground, redteam, incidents, intelligence
│       ├── lib/            # central api.ts, utils.ts
│       ├── styles/         # index.css
│       └── types/          # api.ts
└── tests/
    ├── conftest.py
    ├── fixtures/
    ├── unit/               # test_rules.py
    ├── integration/        # test_api, test_policies, test_redteam, test_timeline, test_incidents, test_intelligence
    └── invariants/         # test_invariants.py (10 invariants)
```

---

## Database Schema & Safe Migrations

Existing tables (`audit_runs`, `calls`, `messages`, `findings`) and historical records are preserved via non-destructive startup migrations (`CREATE TABLE IF NOT EXISTS` and safe `PRAGMA table_info` column checks adding `audit_runs.policy_version_id`):

- **Policy Versioning:** `policies`, `policy_versions`, `policy_simulations`, `simulation_findings`
- **Red-Team Simulator:** `redteam_scenarios`, `redteam_runs`, `redteam_results`
- **Human Review & Incidents:** `incidents` (`UNIQUE(finding_id)`), `incident_reviews`, `review_notes`
- **Composite Analytics Indexes:** `idx_calls_agent_started`, `idx_findings_rule_severity`, plus status/severity/rule/run indexes across `calls`, `findings`, and `incidents`.

---

## API Documentation (`/api/v1`)

| Domain | Endpoints |
| --- | --- |
| **Core Auditing** | `GET /health`, `POST /audits`, `POST /audits/sample`, `GET /audits`, `GET /audits/{run_id}`, `GET /audits/{run_id}/calls`, `GET /calls`, `GET /calls/{call_id}`, `GET /dashboard/summary`, `GET /rules`, `GET /system/benchmark` |
| **Policies & Playground** | `GET /policies`, `POST /policies`, `GET /policies/{policy_id}`, `GET /policies/{policy_id}/versions`, `POST /policies/{policy_id}/versions`, `POST /policies/{policy_id}/simulate`, `POST /policies/{policy_id}/activate`, `GET /policies/simulations/{simulation_id}` |
| **Red-Team Simulator** | `GET /redteam/scenarios`, `POST /redteam/scenarios`, `GET /redteam/scenarios/{scenario_id}`, `POST /redteam/runs`, `GET /redteam/runs`, `GET /redteam/runs/{run_id}`, `GET /redteam/runs/{run_id}/results` |
| **Conversation Replay** | `GET /calls/{call_id}/timeline`, `GET /calls/{call_id}/timeline/{event_id}`, `GET /calls/{call_id}/findings/{finding_id}/context` |
| **Incident Management** | `GET /incidents`, `POST /incidents`, `GET /incidents/{incident_id}`, `POST /incidents/{incident_id}/assign`, `POST /incidents/{incident_id}/review`, `GET /incidents/{incident_id}/history`, `POST /incidents/{incident_id}/resolve` |
| **Cross-Call Intelligence** | `GET /intelligence/overview`, `GET /intelligence/agents`, `GET /intelligence/rules`, `GET /intelligence/trends`, `GET /intelligence/anomalies` |

---

## Run, Test & Benchmark Instructions

### Docker Single-Command Execution
```bash
make run
```
Builds the multi-stage Docker image and starts EchoGuard on `http://localhost:8000`.

### Local Execution (Windows PowerShell / No Docker)
```powershell
pip install -r requirements.txt
cd src/frontend; npm ci; npm run build; cd ../..
$env:PYTHONPATH = "src/backend"
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### Automated Tests (31 Unit, Integration & Invariant Tests)
```bash
python -m pytest
```

### 100,000-Call Benchmark Comparison (Baseline vs. Post-Integration)
```bash
python scripts/generate_dataset.py --count 100000 --seed 42 --output data/benchmark_100k.jsonl
python scripts/benchmark.py --count 100000 --seed 42 --dataset data/benchmark_100k.jsonl --output benchmarks/latest_benchmark.json
```

| Metric (`seed=42`, `100,000` calls, Windows 11 / Python 3.13.1 / 16 cores) | Original Baseline (`44b505f`) | Post-Integration (5 Features) |
| --- | --- | --- |
| Calls Processed / Clean / Flagged / Errors | 100,000 / 73,643 / 26,357 / 0 | 100,000 / 73,643 / 26,357 / 0 |
| Total Findings (`RULE-001..006`) | 26,357 | 26,357 |
| Wall Time (Streaming + Validation + Eval + Redaction + SQLite WAL) | 84.9709 s | 46.5583 s |
| Throughput | 1,176.87 calls/sec | 2,147.84 calls/sec |
| Latency `p50` / `p95` / `p99` | 0.4955 / 1.2731 / 2.2927 ms | 0.2880 / 0.5403 / 0.8594 ms |
| Peak Python Memory (RSS) | 46.691 MB | 50.648 MB (+3.96 MB) |

> **Benchmark Scope:** Both runs demonstrate single-node prototype capacity on synthetic JSONL inputs, not a guaranteed multi-tenant production SLA. Exact rule breakdown and finding counts matched bit-for-bit (`0` regression).

---

## Known Limitations

- Deterministic rules rely on curated lexical/structural patterns and structured `tool_events`; novel paraphrasing outside supported policy configurations requires adding rules or phrases.
- Policy simulations run on **redacted** stored historical transcripts (`[REDACTED_EMAIL]`, etc.), so testing newly loosened/tightened `RULE-001` PII patterns on historical DB records will not re-expose redacted PII; use Red-Team synthetic scenarios to verify `RULE-001` changes.
- Human review reviewer identifiers are prototype operator labels; production deployment requires SSO/JWT authentication and role-based access control.
- Anomaly detection uses explainable threshold rules and baseline z-scores (with minimum sample sizes) rather than causal or ML time-series models.
- Single-node SQLite WAL supports concurrent reads with one active writer; horizontal multi-pod scale requires PostgreSQL/ClickHouse and queue-backed workers.
