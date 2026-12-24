"""ADQL query construction.

Queries are built from a curated :class:`~skyquery_vo.registry.CatalogueSpec`
and validated numeric parameters only.  No user-supplied text is ever
interpolated into ADQL: table and column names come from the registry, and
every number is formatted from a checked ``float``/``int``.  This is what
makes it safe to expose cone searches through the web API without turning
it into a general ADQL proxy.

The **probe row** technique
---------------------------
A cone search with a user limit ``N`` requests ``TOP N+1`` rows.  If ``N+1``
rows come back, the client knows that more sources match than the user asked
for, without relying on the service to report it; the extra row is dropped
before results are returned.  See :mod:`skyquery_vo.validation`.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

import astropy.units as u

from .exceptions import InvalidInputError
from .registry import CatalogueSpec

__all__ = ["SEPARATION_COLUMN", "ConeQuery", "build_cone_query"]

#: Name of the computed angular-separation column (degrees).
SEPARATION_COLUMN = "ang_sep"

_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)?$")


def _ident(name: str) -> str:
    """Return ``name`` if it is a plain ADQL identifier, else raise."""
    if not _IDENT.match(name):
        raise InvalidInputError(f"Refusing to use {name!r} as an ADQL identifier.")
    return name


def _num(value: float) -> str:
    """Format a finite float for ADQL without locale or exponent surprises."""
    if not math.isfinite(value):
        raise InvalidInputError(f"Non-finite numeric value {value!r} in query.")
    return f"{value:.10f}".rstrip("0").rstrip(".") if value != 0 else "0"


@dataclass(frozen=True)
class ConeQuery:
    """A fully specified cone search, ready to send to a TAP service.

    Attributes
    ----------
    adql : str
        The exact ADQL text sent to the service.
    ra_deg, dec_deg, radius_deg : float
        Cone centre (ICRS) and radius.
    limit : int
        Maximum number of rows the *user* wants.
    probe_limit : int
        ``limit + 1``: the ``TOP`` value actually requested (probe row).
    columns : tuple of str
        Remote column names selected (plus the computed separation column).
    order_by_distance : bool
        Whether rows are ordered by distance from the centre, which makes a
        TOP-limited selection deterministic: the *nearest* N sources.
    mag_limit : float or None
        Optional faint limit applied to G-band magnitude.
    """

    adql: str
    ra_deg: float
    dec_deg: float
    radius_deg: float
    limit: int
    probe_limit: int
    columns: tuple[str, ...]
    order_by_distance: bool
    mag_limit: float | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "adql": self.adql,
            "ra_deg": self.ra_deg,
            "dec_deg": self.dec_deg,
            "radius_deg": self.radius_deg,
            "limit": self.limit,
            "probe_limit": self.probe_limit,
            "columns": list(self.columns),
            "order_by_distance": self.order_by_distance,
            "mag_limit": self.mag_limit,
        }


def build_cone_query(
    spec: CatalogueSpec,
    ra_deg: float,
    dec_deg: float,
    radius: u.Quantity | float,
    *,
    limit: int | None = None,
    columns: list[str] | None = None,
    order_by_distance: bool = True,
    mag_limit: float | None = None,
) -> ConeQuery:
    """Build an ADQL cone search for ``spec``.

    Parameters
    ----------
    spec : CatalogueSpec
        Catalogue to query.
    ra_deg, dec_deg : float
        ICRS cone centre in degrees.
    radius : Quantity or float
        Cone radius (floats are degrees).
    limit : int, optional
        Maximum rows wanted; defaults to ``spec.default_limit`` and may not
        exceed ``spec.max_limit``.
    columns : list of str, optional
        Subset of logical keys or remote names from ``spec.columns``.
        Required columns (identifier, RA, Dec) are always included.
    order_by_distance : bool
        Order by angular separation from the centre (default ``True``).
    mag_limit : float, optional
        Keep only sources with G magnitude brighter than (``<=``) this value.
        Note this also removes sources with no G magnitude.

    Returns
    -------
    ConeQuery

    Examples
    --------
    >>> from skyquery_vo.registry import get_catalogue
    >>> q = build_cone_query(get_catalogue("gaia_dr3"), 56.75, 24.1167, 0.1, limit=100)
    >>> print(q.adql.splitlines()[0])
    SELECT TOP 101
    """
    radius_deg = float(u.Quantity(radius, u.deg).to_value(u.deg))
    if not (0 < radius_deg <= 180):
        raise InvalidInputError(f"Radius {radius_deg} deg out of range.")
    if not (-90 <= dec_deg <= 90) or not (0 <= ra_deg < 360):
        raise InvalidInputError(f"Cone centre ({ra_deg}, {dec_deg}) out of range.")

    if limit is None:
        limit = spec.default_limit
    if isinstance(limit, bool) or not isinstance(limit, int):
        raise InvalidInputError(f"Row limit must be an integer; got {limit!r}.")
    if not (1 <= limit <= spec.max_limit):
        raise InvalidInputError(f"Row limit {limit} outside 1..{spec.max_limit} for catalogue {spec.id!r}.")

    selected = list(spec.columns)
    if columns:
        wanted = set(columns)
        unknown = wanted - {c.key for c in spec.columns} - {c.name for c in spec.columns}
        if unknown:
            raise InvalidInputError(f"Unknown column(s) for {spec.id!r}: {', '.join(sorted(unknown))}.")
        selected = [c for c in spec.columns if c.required or c.key in wanted or c.name in wanted]

    col_names = tuple(_ident(c.name) for c in selected)
    ra_col, dec_col = _ident(spec.ra_column), _ident(spec.dec_column)
    table = _ident(spec.table)

    point = f"POINT('ICRS', {ra_col}, {dec_col})"
    centre = f"POINT('ICRS', {_num(ra_deg)}, {_num(dec_deg)})"
    circle = f"CIRCLE('ICRS', {_num(ra_deg)}, {_num(dec_deg)}, {_num(radius_deg)})"

    where = [f"1 = CONTAINS({point}, {circle})"]
    if mag_limit is not None:
        mag_col = spec.column("g_mag")
        if mag_col is None:
            raise InvalidInputError(f"Catalogue {spec.id!r} has no G magnitude column.")
        if not (-5 <= float(mag_limit) <= 30):
            raise InvalidInputError(f"Magnitude limit {mag_limit} outside -5..30.")
        where.append(f"{_ident(mag_col.name)} <= {_num(float(mag_limit))}")

    probe_limit = limit + 1
    lines = [
        f"SELECT TOP {probe_limit}",
        "  " + ",\n  ".join(col_names) + ",",
        f"  DISTANCE({point}, {centre}) AS {SEPARATION_COLUMN}",
        f"FROM {table}",
        "WHERE " + "\n  AND ".join(where),
    ]
    if order_by_distance:
        lines.append(f"ORDER BY {SEPARATION_COLUMN} ASC")

    return ConeQuery(
        adql="\n".join(lines),
        ra_deg=float(ra_deg),
        dec_deg=float(dec_deg),
        radius_deg=radius_deg,
        limit=limit,
        probe_limit=probe_limit,
        columns=(*col_names, SEPARATION_COLUMN),
        order_by_distance=order_by_distance,
        mag_limit=None if mag_limit is None else float(mag_limit),
    )
