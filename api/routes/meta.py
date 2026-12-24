"""Health, version and catalogue metadata endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from skyquery_vo import __version__, list_catalogues
from skyquery_vo.provenance import software_versions
from skyquery_vo.validation import STATUS_DESCRIPTIONS

from ..schemas import HealthResponse

router = APIRouter()


@router.get("/health", response_model=HealthResponse, tags=["meta"])
def health() -> dict[str, Any]:
    """Liveness probe.  Does not contact remote services."""
    return {"status": "ok", "version": __version__, "software": software_versions()}


@router.get("/api/catalogues", tags=["catalogues"])
def catalogues() -> list[dict[str, Any]]:
    """Curated catalogues the API can query, with citations and column metadata."""
    return [spec.to_dict() for spec in list_catalogues()]


@router.get("/api/statuses", tags=["meta"])
def statuses() -> dict[str, str]:
    """Meaning of each validation status value."""
    return {status.value: text for status, text in STATUS_DESCRIPTIONS.items()}
