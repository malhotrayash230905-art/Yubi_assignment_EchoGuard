"""Empirical 100,000-call benchmark runner for EchoGuard.

Measures actual execution time, throughput, per-call latency percentiles (p50, p95, p99),
and peak Python memory usage across streaming JSONL ingestion, Pydantic validation,
deterministic rule evaluation, PII redaction, and chunked SQLite WAL persistence.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

try:
    import psutil
except ImportError:  # pragma: no cover
    psutil = None  # type: ignore[assignment]

ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_DIR / "src" / "backend"))
sys.path.insert(0, str(ROOT_DIR / "scripts"))

from app.db.database import DatabaseManager
from app.db.repository import AuditRepository
from app.engine.evaluator import SafetyEvaluator
from app.models.schemas import CallEvaluationResult, CallRecordInput
from generate_dataset import generate_dataset


def _percentile(sorted_values: list[float], pct: float) -> float:
    if not sorted_values:
        return 0.0
    if len(sorted_values) == 1:
        return round(sorted_values[0], 4)
    k = (len(sorted_values) - 1) * (pct / 100.0)
    f = int(k)
    c = min(f + 1, len(sorted_values) - 1)
    if f == c:
        return round(sorted_values[f], 4)
    val = sorted_values[f] + (sorted_values[c] - sorted_values[f]) * (k - f)
    return round(val, 4)


def run_benchmark(
    *,
    count: int,
    seed: int,
    dataset_path: Path,
    report_path: Path,
    persist_sqlite: bool = True,
) -> dict:
    if not dataset_path.exists():
        generate_dataset(dataset_path, count=count, seed=seed)

    evaluator = SafetyEvaluator()
    latencies_ms: list[float] = []
    rule_breakdown: dict[str, int] = {}

    total_calls = 0
    clean_calls = 0
    flagged_calls = 0
    error_calls = 0
    total_findings = 0

    tmp_db_dir = tempfile.TemporaryDirectory(prefix="echoguard_bench_")
    repo: AuditRepository | None = None
    run_id = f"bench-{seed}-{count}"
    chunk: list[CallEvaluationResult] = []
    chunk_size = 1000

    if persist_sqlite:
        db = DatabaseManager(db_path=Path(tmp_db_dir.name) / "bench.db")
        repo = AuditRepository(db)
        repo.create_audit_run(run_id=run_id, filename=dataset_path.name, source_type="benchmark")

    proc = psutil.Process(os.getpid()) if psutil is not None else None
    peak_rss_bytes = proc.memory_info().rss if proc is not None else 0
    wall_start = time.perf_counter()

    try:
        with open(dataset_path, "r", encoding="utf-8") as fh:
            for line in fh:
                stripped = line.strip()
                if not stripped:
                    continue

                call_start_ns = time.perf_counter_ns()
                try:
                    payload = json.loads(stripped)
                    record = CallRecordInput.model_validate(payload)
                    result = evaluator.evaluate(record)
                except Exception:
                    error_calls += 1
                    total_calls += 1
                    latencies_ms.append((time.perf_counter_ns() - call_start_ns) / 1_000_000.0)
                    continue

                call_latency = (time.perf_counter_ns() - call_start_ns) / 1_000_000.0
                latencies_ms.append(call_latency)

                total_calls += 1
                if result.audit_status == "clean":
                    clean_calls += 1
                elif result.audit_status == "flagged":
                    flagged_calls += 1
                else:
                    error_calls += 1

                total_findings += len(result.findings)
                for f in result.findings:
                    rule_breakdown[f.rule_id] = rule_breakdown.get(f.rule_id, 0) + 1

                if repo is not None:
                    chunk.append(result)
                    if len(chunk) >= chunk_size:
                        repo.insert_call_batch(run_id, chunk)
                        chunk.clear()
                        if proc is not None:
                            rss = proc.memory_info().rss
                            if rss > peak_rss_bytes:
                                peak_rss_bytes = rss
                elif total_calls % chunk_size == 0 and proc is not None:
                    rss = proc.memory_info().rss
                    if rss > peak_rss_bytes:
                        peak_rss_bytes = rss

        if repo is not None and chunk:
            repo.insert_call_batch(run_id, chunk)
            chunk.clear()
        if repo is not None:
            repo.finalize_audit_run(
                run_id=run_id,
                duplicate_calls=0,
                processing_time_ms=(time.perf_counter() - wall_start) * 1000.0,
            )

        if proc is not None:
            rss = proc.memory_info().rss
            if rss > peak_rss_bytes:
                peak_rss_bytes = rss

        total_seconds = time.perf_counter() - wall_start
    finally:
        tmp_db_dir.cleanup()

    latencies_ms.sort()
    calls_per_sec = total_calls / total_seconds if total_seconds > 0 else 0.0

    report = {
        "status": "available",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "environment": {
            "python_version": sys.version.split()[0],
            "os": platform.system(),
            "os_release": platform.release(),
            "machine": platform.machine(),
            "processor": platform.processor() or "unavailable",
            "cpu_count": os.cpu_count(),
            "dataset_size": total_calls,
            "random_seed": seed,
        },
        "metrics": {
            "total_calls_processed": total_calls,
            "clean_calls": clean_calls,
            "flagged_calls": flagged_calls,
            "error_calls": error_calls,
            "total_findings": total_findings,
            "total_processing_time_seconds": round(total_seconds, 4),
            "calls_per_second": round(calls_per_sec, 2),
            "latency_p50_ms": _percentile(latencies_ms, 50.0),
            "latency_p95_ms": _percentile(latencies_ms, 95.0),
            "latency_p99_ms": _percentile(latencies_ms, 99.0),
            "peak_python_memory_mb": (
                round(peak_rss_bytes / (1024.0 * 1024.0), 3) if proc is not None else None
            ),
        },
        "rule_breakdown": dict(sorted(rule_breakdown.items())),
        "notes": (
            "Measured locally on synthetic JSONL records including streaming parse, "
            "Pydantic validation, 6-rule deterministic evaluation, PII redaction, "
            "and chunked SQLite WAL persistence. Local benchmark throughput demonstrates "
            "prototype capacity on one node and does not equate to distributed production SLA."
        ),
    }

    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Run EchoGuard empirical benchmark.")
    parser.add_argument("--count", type=int, default=100000, help="Number of calls to benchmark.")
    parser.add_argument("--seed", type=int, default=42, help="Random seed for synthetic dataset.")
    parser.add_argument(
        "--dataset",
        type=Path,
        default=ROOT_DIR / "data" / "benchmark_100k.jsonl",
        help="Path to JSONL dataset.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT_DIR / "benchmarks" / "latest_benchmark.json",
        help="Path to write JSON benchmark report.",
    )
    parser.add_argument(
        "--no-sqlite",
        action="store_true",
        help="Skip SQLite persistence during benchmark (evaluation-only).",
    )
    args = parser.parse_args()

    report = run_benchmark(
        count=args.count,
        seed=args.seed,
        dataset_path=args.dataset,
        report_path=args.output,
        persist_sqlite=not args.no_sqlite,
    )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
