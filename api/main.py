"""SkyQuery VO web API.

Run locally::

    uvicorn api.main:app --reload

OpenAPI documentation is served at ``/docs`` and ``/openapi.json``.
"""

from __future__ import annotations

import logging
import time
import uuid
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from skyquery_vo import SkyQuery, __version__
from skyquery_vo.exceptions import (
    InvalidInputError,
    ServiceError,
    ServiceTimeoutError,
    SkyQueryError,
    TargetResolutionError,
)
from skyquery_vo.validation import failed_report

from .config import Settings, get_settings
from .routes import meta, queries
from .services.query_service import QueryService
from .services.store import RateLimiter

logger = logging.getLogger("skyquery_vo.api")


def _error(
    status: int,
    kind: str,
    message: str,
    *,
    transient: bool = False,
    validation: bool = False,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    body: dict[str, Any] = {"error": {"type": kind, "message": message, "transient": transient}}
    if validation:
        body["validation"] = failed_report(message).to_dict()
    return JSONResponse(status_code=status, content=body, headers=headers)


def create_app(settings: Settings | None = None, client: SkyQuery | None = None) -> FastAPI:
    settings = settings or get_settings()
    logging.basicConfig(
        level=settings.log_level.upper(),
        format='{"time":"%(asctime)s","level":"%(levelname)s","logger":"%(name)s","message":"%(message)s"}',
    )
    app = FastAPI(
        title="SkyQuery VO API",
        version=__version__,
        description=(
            "Bounded cone searches on curated Virtual Observatory catalogues, with "
            "query-completeness validation and provenance. Built on PyVO and Astropy."
        ),
        license_info={"name": "MIT"},
    )
    app.state.settings = settings
    app.state.query_service = QueryService(settings, client)
    app.state.rate_limiter = RateLimiter(settings.rate_limit_per_minute)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
        expose_headers=["Content-Disposition", "X-Request-ID"],
    )

    @app.middleware("http")
    async def request_log(request: Request, call_next: Any) -> Any:
        rid = uuid.uuid4().hex[:12]
        t0 = time.perf_counter()
        response = await call_next(request)
        response.headers["X-Request-ID"] = rid
        response.headers["X-Content-Type-Options"] = "nosniff"
        # Client IPs are deliberately not logged.
        logger.info(
            "%s %s %s %d %.0fms",
            rid,
            request.method,
            request.url.path,
            response.status_code,
            (time.perf_counter() - t0) * 1000,
        )
        return response

    @app.exception_handler(InvalidInputError)
    async def _invalid(_: Request, exc: InvalidInputError) -> JSONResponse:
        return _error(422, "invalid_input", str(exc))

    @app.exception_handler(TargetResolutionError)
    async def _unresolved(_: Request, exc: TargetResolutionError) -> JSONResponse:
        if exc.transient:
            return _error(503, "resolver_unavailable", str(exc), transient=True)
        return _error(404, "target_not_resolved", str(exc))

    @app.exception_handler(ServiceTimeoutError)
    async def _timeout(_: Request, exc: ServiceTimeoutError) -> JSONResponse:
        return _error(504, "service_timeout", str(exc), transient=True, validation=True)

    @app.exception_handler(ServiceError)
    async def _service(_: Request, exc: ServiceError) -> JSONResponse:
        status = 503 if exc.transient else 502
        return _error(status, type(exc).__name__, str(exc), transient=exc.transient, validation=True)

    @app.exception_handler(SkyQueryError)
    async def _other(_: Request, exc: SkyQueryError) -> JSONResponse:
        return _error(500, type(exc).__name__, str(exc))

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        parts = []
        for e in exc.errors():
            loc = ".".join(str(p) for p in e["loc"] if p != "body")
            parts.append(f"{loc}: {e['msg']}" if loc else str(e["msg"]))
        msgs = "; ".join(parts)
        return _error(422, "invalid_input", msgs)

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        kind = {404: "not_found", 429: "rate_limited"}.get(exc.status_code, "http_error")
        return _error(
            exc.status_code,
            kind,
            str(exc.detail),
            transient=exc.status_code == 429,
            headers=getattr(exc, "headers", None),
        )

    app.include_router(meta.router)
    app.include_router(queries.router)
    return app


app = create_app()
