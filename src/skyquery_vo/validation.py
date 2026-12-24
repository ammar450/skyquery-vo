"""Query-completeness assessment and data-quality validation.

This module answers a narrow, important question: *did the query return
everything it was defined to return?*  It does **not** answer whether the
catalogue itself is complete (Gaia DR3 is incomplete for very bright stars,
G < ~3, in crowded fields and at its faint limit) and it does not infer
completeness from an HTTP 200 response or from a row count.

Evidence used, in order of reliability:

1. ``QUERY_STATUS`` ``INFO`` elements in the VOTable (TAP 1.1 / DALI).  An
   ``OVERFLOW`` value means the service stopped returning rows because a
   limit (``MAXREC`` or a hard limit) was reached.  The INFO may appear in
   the RESOURCE before *or after* the TABLE, or at the document root; all
   locations are scanned.
2. :class:`pyvo.dal.DALOverflowWarning` raised while PyVO parsed the
   response.
3. The *probe row*: SkyQuery asks for ``limit + 1`` rows, so receiving
   ``limit + 1`` proves that more matching sources exist than the user
   asked for, regardless of what the service reports.

A response that carries no ``QUERY_STATUS`` at all is classified as
``UNKNOWN`` completeness: PyVO treats a missing status as OK, but the
absence of evidence of truncation is not evidence of completeness.
"""

from __future__ import annotations

import warnings
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

import astropy.units as u
import numpy as np
from astropy.coordinates import SkyCoord
from astropy.table import Table

from .queries import SEPARATION_COLUMN, ConeQuery
from .registry import CatalogueSpec

__all__ = [
    "STATUS_DESCRIPTIONS",
    "CompletenessStatus",
    "QueryStatusInfo",
    "ValidationIssue",
    "ValidationReport",
    "extract_query_status",
    "failed_report",
    "validate_result",
]


class CompletenessStatus(StrEnum):
    """Overall status of a query result."""

    COMPLETE = "complete"
    TRUNCATED = "truncated"
    USER_LIMITED = "user_limited"
    EMPTY = "empty"
    VALIDATION_WARNING = "validation_warning"
    UNKNOWN = "unknown"
    FAILED = "failed"


STATUS_DESCRIPTIONS: dict[CompletenessStatus, str] = {
    CompletenessStatus.COMPLETE: (
        "Complete within the defined query: the service reported QUERY_STATUS=OK, no "
        "overflow was signalled and fewer rows than the user limit were returned. This "
        "says nothing about the completeness of the catalogue itself."
    ),
    CompletenessStatus.TRUNCATED: (
        "Truncated by the service: an OVERFLOW was signalled before the user's row "
        "limit was reached, so matching sources are missing. Reduce the radius, add "
        "selection criteria, or use an asynchronous query with a larger MAXREC."
    ),
    CompletenessStatus.USER_LIMITED: (
        "Limited by the user's row limit: more sources match the cone than were "
        "requested. The returned rows are the nearest to the centre when ordered by "
        "distance. Increase the limit or reduce the radius for a complete selection."
    ),
    CompletenessStatus.EMPTY: ("The query executed successfully but no sources match the selection."),
    CompletenessStatus.VALIDATION_WARNING: (
        "Complete within the defined query, but the data failed one or more quality checks (see issues)."
    ),
    CompletenessStatus.UNKNOWN: (
        "Completeness cannot be established: the service did not report QUERY_STATUS "
        "or the evidence is contradictory. Treat the result as possibly incomplete."
    ),
    CompletenessStatus.FAILED: ("The query failed; no scientific result is available."),
}


@dataclass(frozen=True)
class QueryStatusInfo:
    """One ``INFO name="QUERY_STATUS"`` element found in a VOTable."""

    location: str
    value: str
    content: str | None

    def to_dict(self) -> dict[str, Any]:
        return {"location": self.location, "value": self.value, "content": self.content}


@dataclass(frozen=True)
class ValidationIssue:
    """A single finding of the validator.

    ``severity`` is ``"info"`` (expected, e.g. Gaia sources without
    parallax), ``"warning"`` (affects interpretation) or ``"error"``
    (result unusable for its purpose).
    """

    code: str
    severity: str
    message: str
    column: str | None = None
    count: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "severity": self.severity,
            "message": self.message,
            "column": self.column,
            "count": self.count,
        }


@dataclass
class ValidationReport:
    """Machine-readable outcome of validating one query result."""

    status: CompletenessStatus
    completeness: CompletenessStatus
    row_count: int
    user_limit: int | None
    probe_row_returned: bool
    query_status: str | None
    query_status_infos: list[QueryStatusInfo] = field(default_factory=list)
    overflow_detected: bool = False
    overflow_evidence: list[str] = field(default_factory=list)
    maxrec_requested: int | None = None
    service_hardlimit: int | None = None
    missing_values: dict[str, int] = field(default_factory=dict)
    issues: list[ValidationIssue] = field(default_factory=list)
    error: str | None = None
    checked_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())

    @property
    def is_complete(self) -> bool:
        """``True`` only if the result is complete *within the defined query*."""
        return self.completeness in (CompletenessStatus.COMPLETE, CompletenessStatus.EMPTY)

    @property
    def warnings(self) -> list[ValidationIssue]:
        return [i for i in self.issues if i.severity in ("warning", "error")]

    @property
    def description(self) -> str:
        return STATUS_DESCRIPTIONS[self.status]

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status.value,
            "completeness": self.completeness.value,
            "description": self.description,
            "is_complete_within_query": self.is_complete,
            "row_count": self.row_count,
            "user_limit": self.user_limit,
            "probe_row_returned": self.probe_row_returned,
            "query_status": self.query_status,
            "query_status_infos": [i.to_dict() for i in self.query_status_infos],
            "overflow_detected": self.overflow_detected,
            "overflow_evidence": list(self.overflow_evidence),
            "maxrec_requested": self.maxrec_requested,
            "service_hardlimit": self.service_hardlimit,
            "missing_values": dict(self.missing_values),
            "issues": [i.to_dict() for i in self.issues],
            "error": self.error,
            "checked_at": self.checked_at,
        }

    def __str__(self) -> str:
        lines = [
            f"Validation status : {self.status.value}",
            f"Completeness      : {self.completeness.value}",
            f"Rows returned     : {self.row_count}"
            + (f" (user limit {self.user_limit})" if self.user_limit is not None else ""),
            f"QUERY_STATUS      : {self.query_status or 'not reported'}",
            "Overflow detected : "
            + (f"yes ({'; '.join(self.overflow_evidence)})" if self.overflow_detected else "no"),
        ]
        if self.error:
            lines.append(f"Error             : {self.error}")
        for issue in self.issues:
            lines.append(f"  [{issue.severity}] {issue.code}: {issue.message}")
        lines.append(self.description)
        return "\n".join(lines)


# --------------------------------------------------------------------------- #
# QUERY_STATUS extraction
# --------------------------------------------------------------------------- #


def extract_query_status(votable: Any) -> list[QueryStatusInfo]:
    """Return every ``QUERY_STATUS`` INFO in a parsed VOTable.

    Parameters
    ----------
    votable : astropy.io.votable.tree.VOTableFile
        Parsed VOTable document.

    Notes
    -----
    DALI places ``QUERY_STATUS`` in the results RESOURCE; services emit an
    ``OVERFLOW`` INFO *after* the TABLE when truncation is discovered while
    streaming.  Older services put it at the document root or inside the
    TABLE.  All locations are reported so the provenance shows where the
    evidence came from.
    """
    found: list[QueryStatusInfo] = []

    def scan(infos: Iterable[Any], location: str) -> None:
        for info in infos:
            if str(getattr(info, "name", "")).upper() == "QUERY_STATUS":
                content = getattr(info, "content", None)
                found.append(
                    QueryStatusInfo(
                        location=location,
                        value=str(info.value).strip().upper(),
                        content=str(content).strip() if content else None,
                    )
                )

    scan(getattr(votable, "infos", []), "VOTABLE")
    for r_idx, resource in enumerate(getattr(votable, "resources", [])):
        rtype = getattr(resource, "type", "") or ""
        scan(resource.infos, f"RESOURCE[{r_idx}]({rtype})")
        for t_idx, table in enumerate(resource.tables):
            scan(getattr(table, "infos", []), f"RESOURCE[{r_idx}]/TABLE[{t_idx}]")
    return found


def _combine_status(infos: Sequence[QueryStatusInfo]) -> str | None:
    values = {i.value for i in infos}
    for v in ("ERROR", "OVERFLOW", "OK"):
        if v in values:
            return v
    return next(iter(values), None)


# --------------------------------------------------------------------------- #
# Data-quality checks
# --------------------------------------------------------------------------- #


def _masked_count(column: Any) -> int:
    data = column
    count = 0
    mask = getattr(data, "mask", None)
    if mask is not None and mask is not np.False_:
        count = int(np.count_nonzero(np.asarray(mask)))
    if np.issubdtype(np.asarray(data).dtype, np.floating):
        values = np.ma.getdata(data)
        nan = np.isnan(values)
        if mask is not None and mask is not np.False_:
            nan &= ~np.asarray(mask)
        count += int(np.count_nonzero(nan))
    return count


def _unit_issue(name: str, actual: Any, expected: str | None) -> ValidationIssue | None:
    if expected is None:
        return None
    if actual is None:
        return ValidationIssue(
            "missing_unit", "warning", f"Column '{name}' has no unit (expected {expected}).", name
        )
    try:
        exp = u.Unit(expected)
        act = u.Unit(actual)
    except ValueError:
        return ValidationIssue(
            "unparseable_unit", "warning", f"Column '{name}' has unparseable unit {actual!r}.", name
        )
    if act == exp:
        return None
    if act.is_equivalent(exp):
        try:
            if np.isclose(act.to(exp), 1.0):
                return None  # e.g. 'mas/yr' vs 'mas / yr'
        except u.UnitsError:
            pass
        return ValidationIssue(
            "unit_scale_mismatch",
            "warning",
            f"Column '{name}' is in {act} but {exp} was expected; values are NOT converted.",
            name,
        )
    return ValidationIssue(
        "unit_mismatch",
        "warning",
        f"Column '{name}' has unit {act}, which is not equivalent to the expected {exp}.",
        name,
    )


def _quality_checks(
    table: Table, spec: CatalogueSpec | None, query: ConeQuery | None
) -> tuple[list[ValidationIssue], dict[str, int]]:
    issues: list[ValidationIssue] = []
    missing: dict[str, int] = {}
    if spec is None:
        return issues, missing

    expected = list(spec.columns)
    if query is not None:
        expected = [c for c in expected if c.name in query.columns]

    present = set(table.colnames)
    for col in expected:
        if col.name not in present:
            issues.append(
                ValidationIssue(
                    "missing_column",
                    "error" if col.required else "warning",
                    f"Expected column '{col.name}' is absent from the response.",
                    col.name,
                )
            )
            continue
        n_missing = _masked_count(table[col.name])
        missing[col.name] = n_missing
        if n_missing:
            sev = "warning" if col.required else "info"
            issues.append(
                ValidationIssue(
                    "missing_values",
                    sev,
                    f"{n_missing} of {len(table)} rows have no value for '{col.name}'.",
                    col.name,
                    n_missing,
                )
            )
        unit_issue = _unit_issue(col.name, table[col.name].unit, col.unit)
        if unit_issue:
            issues.append(unit_issue)

    if len(table) == 0:
        return issues, missing

    # Identifiers: integer dtype (precision) and uniqueness
    if spec.id_column in present:
        ids = table[spec.id_column]
        if not np.issubdtype(np.asarray(ids).dtype, np.integer):
            issues.append(
                ValidationIssue(
                    "identifier_dtype",
                    "warning",
                    f"'{spec.id_column}' is {ids.dtype}, not an integer type; 64-bit "
                    "identifiers may have lost precision.",
                    spec.id_column,
                )
            )
        values = np.ma.compressed(np.ma.asarray(ids))
        _, counts = np.unique(values, return_counts=True)
        n_dup = int(np.sum(counts[counts > 1]))
        if n_dup:
            issues.append(
                ValidationIssue(
                    "duplicate_identifiers",
                    "warning",
                    f"{n_dup} rows share {int(np.sum(counts > 1))} duplicated '{spec.id_column}' values.",
                    spec.id_column,
                    n_dup,
                )
            )

    # Coordinates: finite and in range, and inside the requested cone
    if spec.ra_column in present and spec.dec_column in present:
        ra: np.ndarray = np.ma.filled(np.ma.asarray(table[spec.ra_column], dtype=float), np.nan)
        dec: np.ndarray = np.ma.filled(np.ma.asarray(table[spec.dec_column], dtype=float), np.nan)
        if table[spec.ra_column].unit is not None and u.Unit(table[spec.ra_column].unit) != u.deg:
            ra = (ra * u.Unit(table[spec.ra_column].unit)).to_value(u.deg)
        if table[spec.dec_column].unit is not None and u.Unit(table[spec.dec_column].unit) != u.deg:
            dec = (dec * u.Unit(table[spec.dec_column].unit)).to_value(u.deg)
        with np.errstate(invalid="ignore"):
            bad = ~np.isfinite(ra) | ~np.isfinite(dec) | (ra < 0) | (ra >= 360) | (np.abs(dec) > 90)
        n_bad = int(np.count_nonzero(bad))
        if n_bad:
            issues.append(
                ValidationIssue(
                    "invalid_coordinates",
                    "warning",
                    f"{n_bad} rows have missing or out-of-range coordinates.",
                    spec.ra_column,
                    n_bad,
                )
            )
        if query is not None and np.any(~bad):
            centre = SkyCoord(query.ra_deg * u.deg, query.dec_deg * u.deg, frame="icrs")
            pos = SkyCoord(ra[~bad] * u.deg, dec[~bad] * u.deg, frame="icrs")
            sep = centre.separation(pos).deg
            tol = 1e-6 * query.radius_deg + 1e-9
            n_out = int(np.count_nonzero(sep > query.radius_deg + tol))
            if n_out:
                issues.append(
                    ValidationIssue(
                        "outside_cone",
                        "warning",
                        f"{n_out} rows lie outside the requested {query.radius_deg:g} deg cone.",
                        None,
                        n_out,
                    )
                )
    return issues, missing


# --------------------------------------------------------------------------- #
# Public entry points
# --------------------------------------------------------------------------- #


def validate_result(
    table: Table,
    *,
    query: ConeQuery | None = None,
    spec: CatalogueSpec | None = None,
    votable: Any | None = None,
    caught_warnings: Iterable[warnings.WarningMessage] = (),
    maxrec: int | None = None,
    hardlimit: int | None = None,
) -> tuple[Table, ValidationReport]:
    """Assess completeness and data quality of a query result.

    Parameters
    ----------
    table : astropy.table.Table
        Rows as returned by the service, *including* the probe row if one
        was returned.
    query : ConeQuery, optional
        The query that produced the table (gives the user limit and cone).
    spec : CatalogueSpec, optional
        Catalogue description, used for column, unit and identifier checks.
    votable : VOTableFile, optional
        The parsed response document, scanned for ``QUERY_STATUS`` INFOs.
    caught_warnings : iterable of warnings.WarningMessage
        Warnings recorded while PyVO executed the query.
    maxrec : int, optional
        ``MAXREC`` value sent with the request.
    hardlimit : int, optional
        The service's advertised hard output limit, if known.

    Returns
    -------
    table : astropy.table.Table
        The table with the probe row (if any) removed.
    report : ValidationReport
    """
    from pyvo.dal.exceptions import DALOverflowWarning

    user_limit = query.limit if query is not None else None
    n_raw = len(table)
    probe = user_limit is not None and n_raw > user_limit
    trimmed = table[:user_limit] if probe and user_limit is not None else table

    infos = extract_query_status(votable) if votable is not None else []
    query_status = _combine_status(infos)

    evidence: list[str] = []
    for info in infos:
        if info.value == "OVERFLOW":
            evidence.append(f"QUERY_STATUS=OVERFLOW in {info.location}")
    for w in caught_warnings:
        if issubclass(w.category, DALOverflowWarning):
            evidence.append(f"DALOverflowWarning: {w.message}")
    overflow = bool(evidence)

    issues, missing = _quality_checks(trimmed, spec, query)

    if query_status == "ERROR":
        completeness = CompletenessStatus.FAILED
    elif overflow:
        completeness = CompletenessStatus.USER_LIMITED if probe else CompletenessStatus.TRUNCATED
    elif probe:
        completeness = CompletenessStatus.USER_LIMITED
    elif query_status is None:
        completeness = CompletenessStatus.UNKNOWN
        issues.append(
            ValidationIssue(
                "query_status_missing",
                "warning",
                "The response carries no QUERY_STATUS INFO element, so truncation cannot be ruled out.",
            )
        )
    elif hardlimit is not None and n_raw >= hardlimit:
        completeness = CompletenessStatus.UNKNOWN
        issues.append(
            ValidationIssue(
                "hardlimit_reached",
                "warning",
                f"Row count {n_raw} reached the service hard limit {hardlimit} without an "
                "OVERFLOW indicator.",
            )
        )
    elif n_raw == 0:
        completeness = CompletenessStatus.EMPTY
    else:
        completeness = CompletenessStatus.COMPLETE

    if completeness is CompletenessStatus.TRUNCATED:
        issues.append(
            ValidationIssue(
                "server_truncation",
                "warning",
                f"The service signalled OVERFLOW after {n_raw} rows, below the user limit "
                f"of {user_limit}. Matching sources are missing from this result.",
            )
        )
    elif completeness is CompletenessStatus.USER_LIMITED:
        issues.append(
            ValidationIssue(
                "user_limit_reached",
                "info",
                f"More than {user_limit} sources match; only the first {user_limit} are returned.",
            )
        )

    status = completeness
    if completeness is CompletenessStatus.COMPLETE and any(
        i.severity in ("warning", "error") for i in issues
    ):
        status = CompletenessStatus.VALIDATION_WARNING
    if completeness is CompletenessStatus.EMPTY and any(i.severity == "error" for i in issues):
        status = CompletenessStatus.VALIDATION_WARNING

    report = ValidationReport(
        status=status,
        completeness=completeness,
        row_count=len(trimmed),
        user_limit=user_limit,
        probe_row_returned=probe,
        query_status=query_status,
        query_status_infos=infos,
        overflow_detected=overflow,
        overflow_evidence=evidence,
        maxrec_requested=maxrec,
        service_hardlimit=hardlimit,
        missing_values=missing,
        issues=issues,
    )
    return trimmed, report


def failed_report(error: BaseException | str, *, query: ConeQuery | None = None) -> ValidationReport:
    """Build a ``FAILED`` report for a query that produced no usable result."""
    message = str(error) if not isinstance(error, str) else error
    return ValidationReport(
        status=CompletenessStatus.FAILED,
        completeness=CompletenessStatus.FAILED,
        row_count=0,
        user_limit=query.limit if query else None,
        probe_row_returned=False,
        query_status=None,
        issues=[
            ValidationIssue(
                "query_failed",
                "error",
                f"{type(error).__name__ if not isinstance(error, str) else 'Error'}: {message}",
            )
        ],
        error=message,
    )


__all__ += ["SEPARATION_COLUMN"]
