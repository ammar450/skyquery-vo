"""HTTP session and retry helpers shared by all service calls.

PyVO performs its HTTP through a :class:`requests.Session`.  Passing our own
session lets SkyQuery apply a default timeout to *every* request PyVO makes
(including VOSI capability fetches and UWS polling) and identify itself with
a descriptive User-Agent.
"""

from __future__ import annotations

import logging
import random
import time
from collections.abc import Callable
from typing import Any, TypeVar

import requests

from ._version import __version__
from .exceptions import MalformedResponseError, QueryExecutionError, ServiceError, ServiceTimeoutError

logger = logging.getLogger("skyquery_vo")

T = TypeVar("T")

TRANSIENT_STATUS = {429, 502, 503, 504}


def _sleep(seconds: float) -> None:
    time.sleep(seconds)


class TimeoutSession(requests.Session):
    """A :class:`requests.Session` with a default timeout for every request."""

    def __init__(self, timeout: float) -> None:
        super().__init__()
        self.default_timeout = timeout
        self.headers["User-Agent"] = (
            f"skyquery-vo/{__version__} (+https://github.com/ammar450/skyquery-vo) "
            + str(self.headers.get("User-Agent", ""))
        ).strip()

    def request(self, method: str | bytes, url: str | bytes, *args: Any, **kwargs: Any) -> Any:  # type: ignore[override]
        kwargs.setdefault("timeout", self.default_timeout)
        return super().request(method, url, *args, **kwargs)


def translate_exception(exc: BaseException, url: str | None = None) -> ServiceError:
    """Map PyVO/requests exceptions to SkyQuery's :class:`ServiceError` family."""
    from pyvo.dal.exceptions import (
        DALFormatError,
        DALQueryError,
        DALRateLimitError,
        DALServiceError,
    )

    if isinstance(exc, ServiceError):
        return exc
    if isinstance(exc, (requests.Timeout, TimeoutError)):
        return ServiceTimeoutError(f"Service did not respond in time: {exc}", url=url)
    if isinstance(exc, requests.ConnectionError):
        return ServiceError(f"Could not connect to service: {exc}", url=url, transient=True)
    if isinstance(exc, DALRateLimitError):
        err = ServiceError(f"Service rate limit exceeded: {exc}", url=url, status_code=429, transient=True)
        err.retry_after = getattr(exc, "retry_after_seconds", None)  # type: ignore[attr-defined]
        return err
    if isinstance(exc, DALQueryError):
        return QueryExecutionError(f"Service reported a query error: {exc}", url=url)
    if isinstance(exc, DALFormatError):
        cause = getattr(exc, "cause", None)
        if isinstance(cause, (requests.Timeout, requests.ConnectionError)):
            return translate_exception(cause, url)
        return MalformedResponseError(f"Response is not a valid VOTable: {exc}", url=url)
    if isinstance(exc, DALServiceError):
        code = getattr(exc, "code", None)
        cause = getattr(exc, "cause", None)
        if isinstance(cause, (requests.Timeout, requests.ConnectionError)):
            return translate_exception(cause, url)
        return ServiceError(
            f"Service error{f' (HTTP {code})' if code else ''}: {exc}",
            url=url,
            status_code=code if isinstance(code, int) else None,
            transient=(code in TRANSIENT_STATUS) if isinstance(code, int) else False,
        )
    return ServiceError(f"Unexpected error talking to service: {exc!r}", url=url)


def with_retries(
    func: Callable[[], T],
    *,
    retries: int,
    url: str | None = None,
    backoff: float = 1.5,
    max_sleep: float = 30.0,
    sleep: Callable[[float], None] | None = None,
) -> T:
    """Call ``func``, retrying transient service failures with jittered backoff.

    Only failures classified as transient (timeouts, connection errors,
    HTTP 429/502/503/504) are retried; query errors and malformed responses
    are raised immediately because repeating them would only add load.
    A ``Retry-After`` value from HTTP 429 is honoured (capped at ``max_sleep``).
    """
    attempt = 0
    while True:
        try:
            return func()
        except Exception as raw:
            exc = translate_exception(raw, url)
            if not exc.transient or attempt >= retries:
                raise exc from raw
            delay = getattr(exc, "retry_after", None) or backoff * (2**attempt)
            delay = min(float(delay), max_sleep) * (0.8 + 0.4 * random.random())
            logger.warning(
                "Transient failure from %s (%s); retry %d/%d in %.1fs",
                url,
                exc,
                attempt + 1,
                retries,
                delay,
            )
            (sleep or _sleep)(delay)
            attempt += 1
