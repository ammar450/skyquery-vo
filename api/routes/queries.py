"""Target resolution, cone search and export endpoints."""

from __future__ import annotations

import re
import tempfile
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask

from skyquery_vo import QueryResult

from ..schemas import ConeSearchRequest, ConeSearchResponse, ErrorResponse, ResolveResponse
from ..services.query_service import QueryService, serialise

router = APIRouter(prefix="/api", tags=["queries"])

_ID = re.compile(r"^[0-9a-f\-]{36}$")
_FORMATS = {
    "votable": ("vot", "application/x-votable+xml"),
    "fits": ("fits", "application/fits"),
    "csv": ("csv", "text/csv"),
    "ecsv": ("ecsv", "text/plain"),
}
_ERRORS: dict[int | str, dict[str, Any]] = {
    422: {"model": ErrorResponse},
    429: {"model": ErrorResponse},
    502: {"model": ErrorResponse},
    503: {"model": ErrorResponse},
    504: {"model": ErrorResponse},
}


def get_service(request: Request) -> QueryService:
    return request.app.state.query_service  # type: ignore[no-any-return]


def rate_limited(request: Request) -> None:
    limiter = request.app.state.rate_limiter
    settings = request.app.state.settings
    client = request.client.host if request.client else "unknown"
    if settings.trust_proxy and request.headers.get("x-forwarded-for"):
        client = request.headers["x-forwarded-for"].split(",")[0].strip()
    wait = limiter.check(client)
    if wait is not None:
        raise HTTPException(
            status_code=429,
            detail=f"Too many queries; retry in {wait:.0f} s. This protects the public VO services.",
            headers={"Retry-After": str(int(wait) + 1)},
        )


@router.get("/resolve", response_model=ResolveResponse, responses=_ERRORS)
def resolve(
    name: str = Query(..., min_length=1, max_length=80, description="Object name, e.g. 'M45'"),
    service: QueryService = Depends(get_service),
    _: None = Depends(rate_limited),
) -> dict[str, Any]:
    """Resolve an object name to ICRS coordinates via CDS Sesame."""
    return service.resolve(name).to_dict()


@router.post("/cone-search", response_model=ConeSearchResponse, responses=_ERRORS)
def cone_search(
    req: ConeSearchRequest,
    service: QueryService = Depends(get_service),
    _: None = Depends(rate_limited),
) -> dict[str, Any]:
    """Run a bounded cone search on a curated catalogue and validate the result.

    Failures of the remote service are returned as errors (HTTP 502/503/504)
    with a ``validation`` object of status ``failed``; results are never
    substituted with cached or synthetic data.
    """
    return serialise(service.cone_search(req))


def _stored(query_id: str, service: QueryService) -> QueryResult:
    if not _ID.match(query_id):
        raise HTTPException(status_code=422, detail="Malformed query id.")
    result = service.store.get(query_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Result expired or unknown; run the query again.")
    return result


def _tmpfile(suffix: str) -> Path:
    fd, name = tempfile.mkstemp(prefix="skyquery-", suffix=suffix)
    import os

    os.close(fd)
    return Path(name)


@router.get("/results/{query_id}/export")
def export(
    query_id: str,
    format: str = Query("votable", pattern="^(votable|fits|csv|ecsv)$"),
    service: QueryService = Depends(get_service),
) -> FileResponse:
    """Download the result table of a recent query."""
    result = _stored(query_id, service)
    ext, media = _FORMATS[format]
    path = _tmpfile("." + ext)
    result.export(path, format=format)
    return FileResponse(
        path,
        media_type=media,
        filename=f"skyquery_{query_id[:8]}.{ext}",
        background=BackgroundTask(path.unlink, missing_ok=True),
    )


@router.get("/results/{query_id}/bundle")
def bundle(query_id: str, service: QueryService = Depends(get_service)) -> FileResponse:
    """Download the reproducibility bundle (zip) of a recent query."""
    result = _stored(query_id, service)
    path = _tmpfile(".zip")
    result.save_bundle(path)
    return FileResponse(
        path,
        media_type="application/zip",
        filename=f"skyquery_{query_id[:8]}_bundle.zip",
        background=BackgroundTask(path.unlink, missing_ok=True),
    )
