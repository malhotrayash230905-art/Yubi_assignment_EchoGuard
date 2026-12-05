# EchoGuard — Technical Submission

**Candidate:** Yash Malhotra | **Roll No:** 23BCE10809 | **Institution:** VIT Bhopal University  
**Problem:** Problem 4 — AI Voice Agent Safety & Invariant Verification  
**Repository / Commit:** `echoguard` (local git repository; commit SHA in final report)

## 1. Problem Definition

Autonomous voice agents handling financial workflows at 100,000 daily calls face compliance and security risks: unmasked PII leakage, bypassed customer consent, prohibited return guarantees, unverified payment/transfer claims, prompt-injection compliance, and missed human escalations. EchoGuard deterministically audits post-call JSONL transcripts and tool events—without external LLM keys—producing redacted, explainable, invariant-verified findings.

## 2. Solution Approach with Use Case

In a regulated lending/bill-pay voice deployment, compliance engineers upload JSONL call batches into EchoGuard. Each call is Pydantic-validated, evaluated across six modular `SafetyRule` plugins cross-checking transcripts against backend `tool_events`, redacted in memory, deduplicated during risk scoring, and persisted in SQLite. Investigators triage flagged calls on Overview, filter by severity/agent/status, and inspect turn-anchored redacted evidence snippets alongside tool execution outcomes.

## 3. User Interface Design

Built with React 19, strict TypeScript, Tailwind CSS, shadcn/ui primitives, Lucide icons, and Recharts in an enterprise fintech palette (`#F8FAFC` background, `#FFFFFF` bordered cards, `#0F172A` navy text, `#2563EB` accent, semantic risk badges) with smooth route transitions:
- **Overview:** API-backed KPIs, daily safety trend chart, severity distribution donut, top triggered rules, and recent critical/high incidents.
- **Call Investigations:** Search, severity/agent/status/run filters, multi-column sorting, and server pagination.
- **Call Detail:** Transcript timeline with highlighted turns and `[REDACTED_*]` tokens, evidence cards, tool events, and risk breakdown.
- **Policy & Performance:** JSONL upload dropzone with error reporting, rule catalog, and live empirical benchmark telemetry.

## 4. System Architecture & Technical Approach

EchoGuard cleanly decouples ingestion, evaluation, persistence, and UI:
1. **Ingestion (`services/audit_service.py`):** Streams `.jsonl` files in 500-call chunks, isolating malformed JSON/schema records as `processing_error` and unlinking temporary uploads in `finally`.
2. **Safety Engine (`engine/`):** Pluggable `SafetyRule` registry (`RULE-001` PII Disclosure, `RULE-002` Consent Violation, `RULE-003` Financial Guarantees, `RULE-004` Unauthorized Action Claim, `RULE-005` Prompt Injection Compliance, `RULE-006` Missed Human Escalation). Deduplicated risk weights (`Critical=40, High=25, Medium=15, Low=5`, capped at `100`).
3. **Privacy (`engine/redactor.py`):** Precompiled regex + Luhn card validation redacts PII across transcripts, evidence, and errors before SQLite storage or logging.
4. **Persistence (`db/`):** SQLite `WAL` mode (`busy_timeout=5000`, foreign keys, explicit transactions) across `audit_runs`, `calls`, `messages`, and `findings`.

## 5. Invariants, Concurrency & Edge Conditions

Ten automated tests in `tests/invariants/test_invariants.py` prove:
1. Identical input produces identical findings and scores.
2. Critical violations never classify as `clean`.
3. Every finding references a valid `turn_id`.
4. Cleartext PII never persists in SQLite or API responses.
5. `UNIQUE(run_id, call_id)` prevents duplicate records within a run.
6. Explicit consent denial flags `critical`, separate from `missing` consent (`low`).
7. Action claims without matching successful `tool_events` flag `critical`.
8. Malformed JSON/schema inputs classify `processing_error`, never silently pass.
9. Rule exceptions fail closed to `processing_error`, never `clean`.
10. Clean boundary calls (negated guarantees, refused injections, masked PII, successful handoffs) yield zero findings.

## 6. Empirical Benchmarks & Performance Metrics

Measured locally on `100,000` synthetic calls (`seed=42`) via `scripts/generate_dataset.py` and `scripts/benchmark.py` (Python `3.13.1`, Windows `11` AMD64, 16-core Intel64 CPU), including streaming parse, Pydantic validation, 6-rule evaluation, PII redaction, and chunked SQLite WAL persistence:
- **Processed:** `100,000` calls (`73,643` clean, `26,357` flagged, `0` errors) | **Findings:** `26,357`
- **Wall Time:** `84.9709 s` | **Throughput:** `1,176.87 calls/sec`
- **Latency:** `p50 = 0.4955 ms`, `p95 = 1.2731 ms`, `p99 = 2.2927 ms`
- **Peak Python RSS:** `46.691 MB`

Demonstrates single-node prototype capacity exceeding 100k calls in ~85s, distinct from distributed production SLAs.

## 7. Trade-Off Analysis & Scalability Limits

- **Deterministic Rules vs. LLM Judge:** Sub-millisecond reproducible auditing at zero API cost, trading off coverage of unseen paraphrasing.
- **SQLite WAL vs. PostgreSQL:** Zero-setup local read concurrency + single writer; multi-replica horizontal scaling requires PostgreSQL/ClickHouse.
- **Batch vs. Streaming:** Post-call JSONL batches maximize audit throughput; live call guardrailing requires Kafka/WebSocket inline evaluation.
- **10x Scale (1M+ calls/day):** Decouple ingestion via object storage + queue-driven stateless Python workers writing to partitioned PostgreSQL.

## 8. AI Assistance Audit Log

- **Tools Used:** Antigravity AI coding assistant for architecture scaffolding, deterministic rule/test authoring, and React/TypeScript UI generation.
- **Incident 1 (Redaction Bug):** Initial `_is_masked_fragment()` checked `"x" in value.lower()` to skip `xxx` masks, unintentionally skipping emails containing `x` (e.g., `@synthetic.example`). **Fix:** Caught via unit/invariant pytest failures; replaced with regex `\*{2,}|[xX]{3,}|\[REDACTED` and re-verified 24/24 passing tests.
- **Incident 2 (Benchmark Distortion):** Initial `benchmark.py` used `tracemalloc`, causing a ~3.4x allocation-hook slowdown (`524` vs `1,791` calls/s). **Fix:** Profiled 1,200 calls with/without `tracemalloc`, switched to zero-overhead chunked `psutil` RSS sampling, and re-ran the 100k benchmark.
