# EchoGuard — Technical Submission

**Submission Header:** Problem 4 – AI Voice Agent Safety & Invariant Verification  
**Candidate Name:** Yash Malhotra  
**Institution & Roll Identifier:** VIT Bhopal University | 23BCE10809  
**GitHub Repository Link:** https://github.com/malhotrayash230905-art/Yubi_assignment_EchoGuard  
**Target Commit Hash:** Frozen `main` branch `HEAD` (exact SHA submitted)

## 1. Problem Definition

Autonomous financial voice agents handling 100,000 daily calls create compliance and security risks: unmasked PII leakage, bypassed consent, prohibited return guarantees, hallucinated action confirmations, prompt-injection compliance, and missed human escalations. EchoGuard deterministically audits post-call JSONL transcripts and tool events—without external LLM keys—producing redacted, explainable, invariant-verified findings.

## 2. Solution Approach with Use Case

Compliance engineers upload JSONL batches into EchoGuard. Each call is Pydantic-validated, evaluated across six modular `SafetyRule` plugins cross-checking transcripts against `tool_events`, redacted in memory before storage, scored without double-counting, and persisted to SQLite WAL. Teams tune and regression-test policies in **Policy Playground**, validate rules in **Red-Team Simulator**, inspect turn evidence in **Conversation Replay**, adjudicate findings in **Incident Management**, and monitor trends in **Cross-Call Intelligence**.

## 3. User Interface Design

React 19, strict TypeScript, Tailwind CSS, shadcn/ui, Lucide icons, and Recharts in a cohesive light fintech palette (`#F8FAFC` canvas, `#FFFFFF` cards, `#0F172A` navy text, `#2563EB` accent):
- **Monitoring (`Overview`, `Call Investigations`, `Cross-Call Intelligence`):** API-backed KPIs, filterable/sortable calls, agent risk rates, rule analytics, and threshold/z-score alerts.
- **Safety & Governance (`Policy Playground`, `Red-Team Simulator`):** Controlled rule editor, regression diffs, 36 built-in + custom scenarios, precision/recall charts.
- **Investigation (`Call Audit & Replay`, `Incident Management`):** Chronological non-audio timeline and validated review lifecycle preserving immutable findings.
- **System (`Upload & Benchmarks`):** JSONL upload dropzone, rule catalog, and live 100k benchmark telemetry.

## 4. System Architecture & Technical Approach

1. **Streaming Ingestion (`services/audit_service.py`):** Streams `.jsonl` files in 500-call chunks, isolating malformed records as `processing_error` and unlinking temp uploads in `finally`.
2. **Deterministic Engine (`engine/`):** Six `SafetyRule` plugins (`RULE-001`..`RULE-006`) with controlled `RulePolicyConfig`, mandatory safety floors, immutable versioning (`Draft`→`Active`→`Archived`), and deduplicated scoring (`Critical=40, High=25, Medium=15, Low=5`, max `100`).
3. **Privacy (`engine/redactor.py`):** Precompiled regex + Luhn validation redacts PII across transcripts, evidence, errors, and review notes before persistence.
4. **Persistence & Analytics (`db/`, `analytics/`):** SQLite `WAL` mode (`busy_timeout=5000`, foreign keys, explicit transactions) with composite indexes for SQL aggregations.

## 5. Invariants, Concurrency & Edge Conditions

Automated tests (`tests/invariants/test_invariants.py`, `tests/integration/`) prove:
1. Identical inputs yield identical findings and scores.
2. Critical violations never classify as `clean`.
3. Every finding references a valid `turn_id`.
4. Cleartext PII never persists in SQLite or API responses.
5. `UNIQUE(run_id, call_id)` prevents duplicate calls; `UNIQUE(finding_id)` prevents duplicate incidents.
6. Explicit consent denial flags `critical`, separate from `missing` consent (`low`).
7. Action claims without matching successful `tool_events` flag `critical`.
8. Malformed JSON/schema inputs classify `processing_error`, never silently pass.
9. Rule exceptions fail closed to `processing_error`, never `clean`.
10. Clean boundary calls yield zero findings; incident transitions validate state without altering machine findings.

## 6. Empirical Benchmarks & Performance Metrics

Measured locally on `100,000` synthetic calls (`seed=42`) via `scripts/generate_dataset.py` and `scripts/benchmark.py` (Python `3.13.1`, Windows `11` AMD64, 16-core Intel64 CPU), covering streaming parse, Pydantic validation, 6-rule evaluation, redaction, and chunked SQLite WAL persistence:
- **Processed:** `100,000` calls (`73,643` clean, `26,357` flagged, `0` errors) | **Findings:** `26,357`
- **Throughput:** `2,147.84 calls/sec` (`46.5583 s` total vs `84.9709 s` / `1,176.87 calls/s` baseline)
- **Latency:** `p50 = 0.2880 ms`, `p95 = 0.5403 ms`, `p99 = 0.8594 ms`
- **Peak Python RSS:** `50.648 MB` (vs `46.691 MB` baseline) | **Red-Team Suite:** `36/36` passed (`100%` precision/recall)

Demonstrates single-node prototype capacity exceeding 100k calls under 1 minute, distinct from distributed production SLAs.

## 7. Trade-Off Analysis & Scalability Limits

- **Deterministic Rules vs. LLM Judge:** Sub-millisecond reproducible auditing at zero API cost, trading off unseen paraphrasing.
- **SQLite WAL vs. PostgreSQL:** Zero-setup read concurrency + single writer; multi-replica writes require PostgreSQL/ClickHouse.
- **Batch vs. Streaming:** Post-call JSONL batches maximize throughput; live guardrailing requires Kafka/WebSocket inline evaluation.
- **10x Scale (1M+ calls/day):** Decouple ingestion via object storage + queue-driven stateless workers writing to partitioned PostgreSQL.

## 8. AI Assistance Audit Log

- **Tools Used:** Antigravity AI coding assistant (Gemini) for architecture scaffolding, rule/test authoring, and React/TypeScript UI.
- **Incident 1 (Redaction Bug):** `_is_masked_fragment()` checked `"x" in value.lower()`, skipping emails like `@synthetic.example`. **Fix:** Caught via pytest; replaced with regex `\*{2,}|[xX]{3,}|\[REDACTED`.
- **Incident 2 (Benchmark Distortion):** `tracemalloc` caused ~3.4× allocation-hook slowdown (`524` vs `1,791` calls/s). **Fix:** Switched to chunked `psutil` RSS sampling.
- **Incident 3 (UI Snap-Back):** `IncidentsPage.tsx` included `selectedId` in `loadList` dependencies while re-reading `?incident_id=`. **Fix:** Removed `selectedId` from deps and cleared stale query params on card selection.
