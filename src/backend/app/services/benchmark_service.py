"""Service for loading verified empirical benchmark reports."""

from __future__ import annotations

import json
from pathlib import Path

from app.core.config import settings
from app.models.schemas import BenchmarkReportResponse


class BenchmarkService:
    """Reads measured benchmark artifacts from disk without fabricating metrics."""

    def __init__(self, report_path: Path | None = None) -> None:
        self.report_path = Path(report_path or settings.benchmark_report_path)

    def get_latest_report(self) -> BenchmarkReportResponse:
        if not self.report_path.exists():
            return BenchmarkReportResponse(
                status="not_run",
                notes=(
                    "No benchmark artifact found yet. Execute scripts/benchmark.py "
                    "to measure 100,000-call throughput and latency percentiles."
                ),
            )

        raw = json.loads(self.report_path.read_text(encoding="utf-8"))
        return BenchmarkReportResponse.model_validate(raw)
