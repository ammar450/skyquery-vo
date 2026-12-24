"""Exception hierarchy for SkyQuery VO.

Every error raised deliberately by the package derives from
:class:`SkyQueryError`, so callers can catch a single base class.  The
subclasses separate *user input* problems (fix the request) from *remote
service* problems (retry later, or choose another service).
"""

from __future__ import annotations


class SkyQueryError(Exception):
    """Base class for all SkyQuery VO errors."""


class InvalidInputError(SkyQueryError, ValueError):
    """A user-supplied value is outside its permitted range or malformed."""


class CoordinateError(InvalidInputError):
    """Coordinates could not be parsed or are outside valid ranges."""


class TargetResolutionError(SkyQueryError):
    """An object name could not be resolved to coordinates.

    ``transient`` is ``True`` when the resolver could not be reached or timed
    out (try again later) rather than not knowing the name.
    """

    def __init__(self, message: str, *, transient: bool = False) -> None:
        super().__init__(message)
        self.transient = transient


class UnknownCatalogueError(InvalidInputError, KeyError):
    """The requested catalogue is not in the curated catalogue registry."""

    def __str__(self) -> str:  # KeyError would otherwise add quotes
        return str(self.args[0]) if self.args else "unknown catalogue"


class ServiceError(SkyQueryError):
    """A remote Virtual Observatory service failed or could not be reached.

    Parameters
    ----------
    message : str
        Human-readable description.
    url : str, optional
        Service endpoint that failed.
    status_code : int, optional
        HTTP status code, if one was received.
    transient : bool
        ``True`` when the failure is plausibly temporary (timeouts, HTTP 429,
        502, 503, 504) and a later retry may succeed.
    """

    def __init__(
        self,
        message: str,
        *,
        url: str | None = None,
        status_code: int | None = None,
        transient: bool = False,
    ) -> None:
        super().__init__(message)
        self.url = url
        self.status_code = status_code
        self.transient = transient


class ServiceTimeoutError(ServiceError):
    """The remote service did not answer within the configured timeout."""

    def __init__(self, message: str, *, url: str | None = None) -> None:
        super().__init__(message, url=url, transient=True)


class QueryExecutionError(ServiceError):
    """The service accepted the request but reported a query error
    (``QUERY_STATUS = ERROR`` or a UWS job in phase ``ERROR``)."""


class MalformedResponseError(ServiceError):
    """The service answered, but the response is not a usable VOTable."""


class ExportError(SkyQueryError):
    """A table or bundle could not be written."""
