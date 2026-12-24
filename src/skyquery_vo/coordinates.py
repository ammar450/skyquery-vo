"""Target resolution, coordinate parsing and angular-radius validation.

All positions handled by SkyQuery VO are expressed in the ICRS frame, which
is the frame of the Gaia DR3 astrometric solution.  Inputs given in another
frame (e.g. Galactic) are transformed with :mod:`astropy.coordinates`.

Name resolution uses :meth:`astropy.coordinates.SkyCoord.from_name`, which
queries the CDS Sesame service (SIMBAD, NED and VizieR name resolvers).
"""

from __future__ import annotations

import re
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import UTC, datetime
from threading import Lock
from typing import Any

import astropy.units as u
from astropy.coordinates import Angle, SkyCoord
from astropy.coordinates.name_resolve import NameResolveError
from astropy.utils.data import conf as data_conf

from .exceptions import CoordinateError, InvalidInputError, TargetResolutionError

__all__ = [
    "Target",
    "parse_coordinates",
    "parse_radius",
    "resolve_name",
    "target_from_input",
]

#: Largest cone radius accepted by default.  Larger cones on Gaia DR3 return
#: millions of rows; they belong in an asynchronous, carefully planned query.
DEFAULT_MAX_RADIUS = 1.0 * u.deg
#: Smallest radius accepted (0.1 arcsec): below this a cone is meaningless at
#: Gaia's astrometric precision for typical use.
MIN_RADIUS = 0.1 * u.arcsec

_NAME_PATTERN = re.compile(r"^[\w\s\-\+\.\*\(\)\[\]'&/:#]{1,80}$", re.UNICODE)


@dataclass(frozen=True)
class Target:
    """A sky position, optionally with the object name it was resolved from.

    Attributes
    ----------
    coord : astropy.coordinates.SkyCoord
        Position in the ICRS frame.
    name : str or None
        Object name as entered by the user (``None`` for raw coordinates).
    resolver : str
        How the position was obtained: ``"sesame"`` for name resolution via
        CDS Sesame, ``"user"`` for coordinates given directly.
    resolved_at : datetime
        UTC time of resolution.  Name resolvers can change their answers over
        time, so this is recorded in the provenance.
    """

    coord: SkyCoord
    name: str | None = None
    resolver: str = "user"
    resolved_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    @property
    def ra_deg(self) -> float:
        """Right ascension in degrees (ICRS)."""
        return float(self.coord.icrs.ra.deg)

    @property
    def dec_deg(self) -> float:
        """Declination in degrees (ICRS)."""
        return float(self.coord.icrs.dec.deg)

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable description of the target."""
        return {
            "name": self.name,
            "ra_deg": self.ra_deg,
            "dec_deg": self.dec_deg,
            "frame": "icrs",
            "ra_hms": str(self.coord.icrs.ra.to_string(unit=u.hourangle, sep=":", precision=2, pad=True)),
            "dec_dms": str(
                self.coord.icrs.dec.to_string(unit=u.deg, sep=":", precision=1, alwayssign=True, pad=True)
            ),
            "resolver": self.resolver,
            "resolved_at": self.resolved_at.isoformat(),
        }

    def __str__(self) -> str:
        label = self.name or "coordinates"
        return f"{label} (ICRS RA={self.ra_deg:.6f} deg, Dec={self.dec_deg:+.6f} deg)"


def _check_ranges(ra_deg: float, dec_deg: float) -> None:
    if not (-90.0 <= dec_deg <= 90.0):
        raise CoordinateError(f"Declination {dec_deg} deg is outside [-90, +90] deg.")
    if not (0.0 <= ra_deg < 360.0):
        raise CoordinateError(f"Right ascension {ra_deg} deg is outside [0, 360) deg.")


def parse_coordinates(
    ra: float | str | u.Quantity | Angle,
    dec: float | str | u.Quantity | Angle,
    *,
    frame: str = "icrs",
    unit: u.UnitBase | str = u.deg,
) -> SkyCoord:
    """Parse and validate a position, returning an ICRS :class:`SkyCoord`.

    Parameters
    ----------
    ra, dec : float, str, Quantity or Angle
        Longitude and latitude in ``frame``.  Floats are interpreted in
        ``unit``; strings may be sexagesimal (``"03h47m24s"``,
        ``"+24d07m00s"``, ``"03:47:24"``).  For ``frame="galactic"`` these are
        Galactic longitude and latitude.
    frame : str
        Input frame name understood by Astropy (``"icrs"``, ``"fk5"``,
        ``"galactic"``...).  The result is always transformed to ICRS.
    unit : astropy unit
        Unit for bare numbers.  Sexagesimal RA strings with colons are read
        as hours when ``frame`` is equatorial.

    Returns
    -------
    astropy.coordinates.SkyCoord
        The position in the ICRS frame.

    Raises
    ------
    CoordinateError
        If the values cannot be parsed or are out of range.

    Examples
    --------
    >>> c = parse_coordinates(56.75, 24.1167)
    >>> round(c.ra.deg, 2), round(c.dec.deg, 4)
    (56.75, 24.1167)
    >>> c = parse_coordinates("03:47:00", "+24:07:00")
    >>> round(c.ra.deg, 2)
    56.75
    """
    try:
        if isinstance(ra, str) and isinstance(dec, str):
            ra_s, dec_s = ra.strip(), dec.strip()
            equatorial = frame.lower() in {"icrs", "fk5", "fk4"}
            if equatorial and (":" in ra_s or " " in ra_s) and not re.search("[hd°]", ra_s):
                coord = SkyCoord(ra_s, dec_s, unit=(u.hourangle, u.deg), frame=frame)
            elif re.search("[hms]", ra_s) or re.search("[dms°'\"]", dec_s):
                coord = SkyCoord(ra_s, dec_s, frame=frame)
            else:
                coord = SkyCoord(float(ra_s), float(dec_s), unit=unit, frame=frame)
        else:
            ra_q = ra if isinstance(ra, (u.Quantity, Angle)) else float(ra) * u.Unit(unit)
            dec_q = dec if isinstance(dec, (u.Quantity, Angle)) else float(dec) * u.Unit(unit)
            dec_deg = float(u.Quantity(dec_q).to_value(u.deg))
            ra_deg = float(u.Quantity(ra_q).to_value(u.deg))
            if frame.lower() == "icrs":
                _check_ranges(ra_deg, dec_deg)
            coord = SkyCoord(ra_q, dec_q, frame=frame)
    except CoordinateError:
        raise
    except (ValueError, TypeError, u.UnitsError) as exc:
        raise CoordinateError(f"Could not parse coordinates ({ra!r}, {dec!r}): {exc}") from exc

    icrs = coord.icrs
    _check_ranges(float(icrs.ra.deg), float(icrs.dec.deg))
    return icrs


def parse_radius(
    radius: float | str | u.Quantity,
    *,
    max_radius: u.Quantity = DEFAULT_MAX_RADIUS,
    unit: u.UnitBase | str = u.deg,
) -> u.Quantity:
    """Validate a cone radius and return it as an angular Quantity in degrees.

    Parameters
    ----------
    radius : float, str or Quantity
        Angular radius.  Floats are read in ``unit``; strings may carry a unit
        (``"6 arcmin"``).
    max_radius : Quantity
        Upper bound; protects public services from very large requests.
    unit : astropy unit
        Unit for bare numbers.

    Raises
    ------
    InvalidInputError
        If the radius is not an angle, is non-positive, or exceeds the bounds.

    Examples
    --------
    >>> parse_radius("6 arcmin")
    <Quantity 0.1 deg>
    """
    try:
        if isinstance(radius, u.Quantity):
            q = radius
        elif isinstance(radius, str):
            q = u.Quantity(radius)
            if q.unit == u.dimensionless_unscaled:
                q = q.value * u.Unit(unit)
        else:
            q = float(radius) * u.Unit(unit)
        q_deg = q.to(u.deg)
    except (ValueError, TypeError, u.UnitsError) as exc:
        raise InvalidInputError(f"Radius {radius!r} is not a valid angle: {exc}") from exc

    if not q_deg.isscalar or not bool(q_deg.value == q_deg.value):  # NaN check
        raise InvalidInputError("Radius must be a finite scalar angle.")
    if q_deg < MIN_RADIUS:
        raise InvalidInputError(f"Radius must be at least {MIN_RADIUS}; got {q}.")
    if q_deg > max_radius:
        raise InvalidInputError(
            f"Radius {q_deg:.4f} exceeds the permitted maximum of {max_radius.to(u.deg)}. "
            "Large cones should be split or run as planned asynchronous queries."
        )
    return q_deg


class _LRU:
    """Tiny thread-safe bounded LRU mapping used for resolver caching."""

    def __init__(self, maxsize: int) -> None:
        self.maxsize = maxsize
        self._data: OrderedDict[str, SkyCoord] = OrderedDict()
        self._lock = Lock()

    def get(self, key: str) -> SkyCoord | None:
        with self._lock:
            if key not in self._data:
                return None
            self._data.move_to_end(key)
            return self._data[key]

    def put(self, key: str, value: SkyCoord) -> None:
        with self._lock:
            self._data[key] = value
            self._data.move_to_end(key)
            while len(self._data) > self.maxsize:
                self._data.popitem(last=False)


_RESOLVER_CACHE = _LRU(maxsize=256)


def resolve_name(name: str, *, timeout: float = 15.0, use_cache: bool = True) -> Target:
    """Resolve an astronomical object name to ICRS coordinates via CDS Sesame.

    Parameters
    ----------
    name : str
        Object name, e.g. ``"Pleiades"``, ``"M31"``, ``"Vega"``.
    timeout : float
        Network timeout in seconds.
    use_cache : bool
        Reuse previous resolutions within this process (bounded LRU cache).

    Returns
    -------
    Target

    Raises
    ------
    InvalidInputError
        If the name contains unexpected characters or is too long.
    TargetResolutionError
        If Sesame cannot resolve the name or cannot be reached.

    Notes
    -----
    Resolution depends on an external service.  The coordinates returned for
    extended objects (clusters, galaxies) are catalogue reference positions,
    not physically defined centres, and may differ between resolvers.
    """
    clean = " ".join(name.split())
    if not clean or not _NAME_PATTERN.match(clean):
        raise InvalidInputError(f"Object name {name!r} is empty, too long or has invalid characters.")

    key = clean.lower()
    cached = _RESOLVER_CACHE.get(key) if use_cache else None
    if cached is not None:
        return Target(coord=cached, name=clean, resolver="sesame")

    try:
        with data_conf.set_temp("remote_timeout", timeout):
            coord = SkyCoord.from_name(clean, frame="icrs")
    except NameResolveError as exc:
        text = str(exc)
        if any(s in text for s in ("took longer", "timed out", "Unable to retrieve", "Connection")):
            raise TargetResolutionError(
                f"The CDS Sesame name resolver did not respond for {clean!r}; it may be "
                "temporarily unavailable. Try again, or enter RA/Dec coordinates directly.",
                transient=True,
            ) from exc
        raise TargetResolutionError(f"CDS Sesame does not know the name {clean!r}.") from exc
    except Exception as exc:  # network errors surface as various types
        raise TargetResolutionError(
            f"Name resolution for {clean!r} failed (resolver unreachable?): {exc}", transient=True
        ) from exc

    coord = coord.icrs
    _RESOLVER_CACHE.put(key, coord)
    return Target(coord=coord, name=clean, resolver="sesame")


_COORD_SPLIT = re.compile(r"[,\s]+")


def target_from_input(
    target: str | SkyCoord | Target | tuple[Any, Any],
    *,
    timeout: float = 15.0,
) -> Target:
    """Turn any supported target description into a :class:`Target`.

    Accepts a :class:`Target`, a :class:`SkyCoord`, an ``(ra, dec)`` tuple,
    a coordinate string such as ``"56.75 +24.1167"`` or
    ``"03:47:00 +24:07:00"``, or an object name to resolve.
    """
    if isinstance(target, Target):
        return target
    if isinstance(target, SkyCoord):
        icrs = target.icrs
        _check_ranges(float(icrs.ra.deg), float(icrs.dec.deg))
        return Target(coord=icrs)
    if isinstance(target, tuple) and len(target) == 2:
        return Target(coord=parse_coordinates(target[0], target[1]))
    if isinstance(target, str):
        parts = [p for p in _COORD_SPLIT.split(target.strip()) if p]
        looks_numeric = len(parts) == 2 and all(
            re.fullmatch(r"[+\-]?[\d.:hmsd°'\"]+", p) and any(ch.isdigit() for ch in p) for p in parts
        )
        if looks_numeric:
            return Target(coord=parse_coordinates(parts[0], parts[1]))
        return resolve_name(target, timeout=timeout)
    raise InvalidInputError(f"Unsupported target type: {type(target).__name__}")
