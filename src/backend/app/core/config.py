"""Application configuration for EchoGuard."""

from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


def _resolve_project_root() -> Path:
    """Resolve repository root from src/backend/app/core/config.py."""
    return Path(__file__).resolve().parents[4]


PROJECT_ROOT = _resolve_project_root()


class Settings(BaseSettings):
    """Runtime configuration with safe local defaults."""

    model_config = SettingsConfigDict(
        env_prefix="ECHOGUARD_",
        env_file=".env",
        extra="ignore",
    )

    app_name: str = "EchoGuard AI Voice Agent Assurance Console"
    app_version: str = "1.0.0"
    api_prefix: str = "/api/v1"

    database_path: Path = PROJECT_ROOT / "data" / "echoguard.db"
    sample_dataset_path: Path = PROJECT_ROOT / "data" / "sample_calls.jsonl"
    benchmark_report_path: Path = PROJECT_ROOT / "benchmarks" / "latest_benchmark.json"
    frontend_dist_dir: Path = PROJECT_ROOT / "src" / "frontend" / "dist"

    max_upload_bytes: int = 100 * 1024 * 1024  # 100 MB
    chunk_size: int = 500
    sqlite_busy_timeout_ms: int = 5000
    seed_sample_on_startup: bool = True

    cors_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ]


settings = Settings()
