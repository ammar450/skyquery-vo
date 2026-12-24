"""Environment-based configuration for the SkyQuery VO web API.

All settings have safe defaults; see ``.env.example``.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, default))
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    """API settings, read once at start-up."""

    #: Origins allowed by CORS (comma-separated in SKYQUERY_CORS_ORIGINS).
    cors_origins: list[str] = field(
        default_factory=lambda: [
            o.strip()
            for o in os.environ.get(
                "SKYQUERY_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
            ).split(",")
            if o.strip()
        ]
    )
    #: Upper bound on rows returned by one API query (protects browser and service).
    max_rows: int = field(default_factory=lambda: _env_int("SKYQUERY_MAX_ROWS", 5000))
    #: Largest cone radius accepted by the API, in arcminutes.
    max_radius_arcmin: float = field(default_factory=lambda: _env_float("SKYQUERY_MAX_RADIUS_ARCMIN", 30.0))
    #: Per-request HTTP timeout towards VO services (seconds).
    service_timeout: float = field(default_factory=lambda: _env_float("SKYQUERY_SERVICE_TIMEOUT", 60.0))
    #: Retries for transient service failures.
    service_retries: int = field(default_factory=lambda: _env_int("SKYQUERY_SERVICE_RETRIES", 1))
    #: Query requests allowed per client per minute.
    rate_limit_per_minute: int = field(default_factory=lambda: _env_int("SKYQUERY_RATE_LIMIT_PER_MINUTE", 20))
    #: Number of recent results kept in memory for export/bundle downloads.
    result_store_size: int = field(default_factory=lambda: _env_int("SKYQUERY_RESULT_STORE_SIZE", 50))
    #: Seconds a stored result stays downloadable.
    result_ttl_seconds: int = field(default_factory=lambda: _env_int("SKYQUERY_RESULT_TTL_SECONDS", 3600))
    #: Trust X-Forwarded-For for rate limiting (only behind a trusted proxy).
    trust_proxy: bool = field(default_factory=lambda: os.environ.get("SKYQUERY_TRUST_PROXY", "0") == "1")
    log_level: str = field(default_factory=lambda: os.environ.get("SKYQUERY_LOG_LEVEL", "INFO"))


def get_settings() -> Settings:
    return Settings()
