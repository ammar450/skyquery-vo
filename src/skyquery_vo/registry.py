"""Curated catalogue registry and Virtual Observatory service discovery.

SkyQuery VO only queries catalogues listed in :data:`CATALOGUES`.  Each entry
records the TAP endpoint, the fully qualified table name, the column names
used by that particular service, the expected units, and the citation the
data provider asks users to give.  Column names are *not* assumed to be the
same across services: the GAVO ``gaia.dr3lite`` table and the ESA
``gaiadr3.gaia_source`` table, for instance, are separate resources whose
schemas are verified independently (see :func:`verify_schema`).

The curated list is deliberate: it keeps the web API from becoming an
open proxy for arbitrary URLs, and it lets every query carry correct
attribution.  :func:`discover_tap_services` additionally searches the IVOA
Registry so researchers can find *other* services to add.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from .exceptions import ServiceError, UnknownCatalogueError

if TYPE_CHECKING:
    import pyvo

__all__ = [
    "CATALOGUES",
    "CatalogueSpec",
    "ColumnSpec",
    "discover_tap_services",
    "get_catalogue",
    "list_catalogues",
]


@dataclass(frozen=True)
class ColumnSpec:
    """One column requested from a catalogue.

    Attributes
    ----------
    key : str
        Service-independent logical name used by SkyQuery (e.g. ``"g_mag"``).
    name : str
        Column name in the remote table (e.g. ``"phot_g_mean_mag"``).
    unit : str or None
        Unit the column is expected to carry (VOUnit string).  ``None`` for
        dimensionless quantities and identifiers.
    required : bool
        If ``True`` the result is unusable without it (identifier, position).
    description : str
        Short human-readable meaning.
    """

    key: str
    name: str
    unit: str | None
    required: bool = False
    description: str = ""


@dataclass(frozen=True)
class CatalogueSpec:
    """Description of one queryable catalogue table on one TAP service."""

    id: str
    title: str
    data_release: str
    service_url: str
    table: str
    id_column: str
    ra_column: str
    dec_column: str
    columns: tuple[ColumnSpec, ...]
    citation: str
    acknowledgement: str
    reference_url: str
    provider: str
    epoch: str = "J2016.0"
    notes: str = ""
    #: The ordering column used to make TOP-limited results deterministic.
    default_limit: int = 2000
    max_limit: int = 50_000
    #: Whether the column names/units were checked against this service's
    #: TAP_SCHEMA by the maintainers (see docs/research-notes.md).
    schema_verified: bool = False
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def column_names(self) -> list[str]:
        """Remote column names in request order."""
        return [c.name for c in self.columns]

    def column(self, key: str) -> ColumnSpec | None:
        """Return the column with logical ``key`` or remote name ``key``."""
        for c in self.columns:
            if key in (c.key, c.name):
                return c
        return None

    def to_dict(self) -> dict[str, Any]:
        """JSON-serialisable summary used by the API and provenance records."""
        return {
            "id": self.id,
            "title": self.title,
            "data_release": self.data_release,
            "service_url": self.service_url,
            "table": self.table,
            "provider": self.provider,
            "epoch": self.epoch,
            "citation": self.citation,
            "acknowledgement": self.acknowledgement,
            "reference_url": self.reference_url,
            "notes": self.notes,
            "schema_verified": self.schema_verified,
            "default_limit": self.default_limit,
            "max_limit": self.max_limit,
            "columns": [
                {
                    "key": c.key,
                    "name": c.name,
                    "unit": c.unit,
                    "required": c.required,
                    "description": c.description,
                }
                for c in self.columns
            ],
        }


_GAIA_DR3_CITATION = (
    "Gaia Collaboration, Vallenari, A., et al. 2023, A&A, 674, A1, "
    "'Gaia Data Release 3. Summary of the content and survey properties', "
    "doi:10.1051/0004-6361/202243940"
)
_GAIA_MISSION_CITATION = (
    "Gaia Collaboration, Prusti, T., et al. 2016, A&A, 595, A1, "
    "'The Gaia mission', doi:10.1051/0004-6361/201629272"
)
_GAIA_ACK = (
    "This work has made use of data from the European Space Agency (ESA) mission Gaia "
    "(https://www.cosmos.esa.int/gaia), processed by the Gaia Data Processing and Analysis "
    "Consortium (DPAC, https://www.cosmos.esa.int/web/gaia/dpac/consortium). Funding for the "
    "DPAC has been provided by national institutions, in particular the institutions "
    "participating in the Gaia Multilateral Agreement."
)


def _gaia_columns() -> tuple[ColumnSpec, ...]:
    # Column names and units follow the Gaia DR3 data model; they were checked
    # against TAP_SCHEMA of each service (docs/research-notes.md).
    return (
        ColumnSpec("source_id", "source_id", None, True, "Gaia DR3 unique source identifier"),
        ColumnSpec("ra", "ra", "deg", True, "Right ascension (ICRS, epoch J2016.0)"),
        ColumnSpec("dec", "dec", "deg", True, "Declination (ICRS, epoch J2016.0)"),
        ColumnSpec("parallax", "parallax", "mas", False, "Parallax"),
        ColumnSpec("parallax_error", "parallax_error", "mas", False, "Standard error of parallax"),
        ColumnSpec("pmra", "pmra", "mas/yr", False, "Proper motion in RA * cos(Dec)"),
        ColumnSpec("pmdec", "pmdec", "mas/yr", False, "Proper motion in Dec"),
        ColumnSpec("g_mag", "phot_g_mean_mag", "mag", False, "G-band mean magnitude (Vega)"),
        ColumnSpec("bp_mag", "phot_bp_mean_mag", "mag", False, "BP-band mean magnitude (Vega)"),
        ColumnSpec("rp_mag", "phot_rp_mean_mag", "mag", False, "RP-band mean magnitude (Vega)"),
        ColumnSpec("ruwe", "ruwe", None, False, "Renormalised unit weight error (astrometric quality)"),
    )


CATALOGUES: dict[str, CatalogueSpec] = {
    "gaia_dr3": CatalogueSpec(
        id="gaia_dr3",
        title="Gaia DR3 gaia_source (ESA Gaia Archive)",
        data_release="Gaia DR3",
        service_url="https://gea.esac.esa.int/tap-server/tap",
        table="gaiadr3.gaia_source",
        id_column="source_id",
        ra_column="ra",
        dec_column="dec",
        columns=_gaia_columns(),
        citation=_GAIA_DR3_CITATION + "; " + _GAIA_MISSION_CITATION,
        acknowledgement=_GAIA_ACK + " Data served by the ESA Gaia Archive.",
        reference_url="https://gea.esac.esa.int/archive/documentation/GDR3/",
        provider="ESA Gaia Archive (ESAC)",
        notes=(
            "The full Gaia DR3 source table at the official ESA Gaia Archive. Column names "
            "and units verified against the service's TAP_SCHEMA (2026-12-24)."
        ),
        schema_verified=True,
    ),
    "gaia_dr3_gavo": CatalogueSpec(
        id="gaia_dr3_gavo",
        title="Gaia DR3 lite (GAVO Data Center)",
        data_release="Gaia DR3",
        service_url="https://dc.g-vo.org/tap",
        table="gaia.dr3lite",
        id_column="source_id",
        ra_column="ra",
        dec_column="dec",
        columns=_gaia_columns(),
        citation=_GAIA_DR3_CITATION + "; " + _GAIA_MISSION_CITATION,
        acknowledgement=_GAIA_ACK
        + " Data served by the German Astrophysical Virtual Observatory (GAVO) Data Center.",
        reference_url="https://dc.g-vo.org/tableinfo/gaia.dr3lite",
        provider="GAVO Data Center (Heidelberg)",
        notes=(
            "A reduced-column copy of the Gaia DR3 gaia_source table maintained by GAVO "
            "(27 columns, all DR3 sources). Schema verified against TAP_SCHEMA on "
            "2026-12-24: all columns used by SkyQuery are present with matching units. "
            "Parallax, proper motions, photometry and RUWE are stored as 32-bit floats "
            "(ESA serves 64-bit for parallax/pm), so values agree with the ESA archive "
            "only to float32 precision (max |diff| ~1e-6 mas in a 304-source test cone; "
            "identical source sets and null patterns). Service limits from VOSI: "
            "default MAXREC 20000, hard limit 16000000."
        ),
        schema_verified=True,
    ),
}


def list_catalogues() -> list[CatalogueSpec]:
    """Return all curated catalogues."""
    return list(CATALOGUES.values())


def get_catalogue(catalogue: str | CatalogueSpec) -> CatalogueSpec:
    """Look up a catalogue by id.

    Raises
    ------
    UnknownCatalogueError
        If ``catalogue`` is not a known id.
    """
    if isinstance(catalogue, CatalogueSpec):
        return catalogue
    try:
        return CATALOGUES[catalogue]
    except KeyError:
        known = ", ".join(sorted(CATALOGUES))
        raise UnknownCatalogueError(
            f"Unknown catalogue {catalogue!r}. Available catalogues: {known}."
        ) from None


@dataclass(frozen=True)
class DiscoveredService:
    """A TAP service found in the IVOA Registry."""

    ivoid: str
    title: str
    access_url: str | None
    description: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "ivoid": self.ivoid,
            "title": self.title,
            "access_url": self.access_url,
            "description": self.description,
        }


def discover_tap_services(
    keyword: str, *, max_results: int = 20, registry_search: Any | None = None
) -> list[DiscoveredService]:
    """Search the IVOA Registry (via PyVO's RegTAP interface) for TAP services.

    Parameters
    ----------
    keyword : str
        Free-text keyword, e.g. ``"gaia dr3"``.
    max_results : int
        Truncate the list to this many services.
    registry_search : callable, optional
        Replacement for :func:`pyvo.registry.search`, used in tests.

    Returns
    -------
    list of DiscoveredService

    Notes
    -----
    Discovery only *lists* services.  SkyQuery does not query discovered
    services automatically: their table schemas, limits and terms of use must
    be reviewed and added to :data:`CATALOGUES` first.
    """
    if registry_search is None:
        import pyvo

        registry_search = pyvo.registry.search
    try:
        records: pyvo.registry.regtap.RegistryResults = registry_search(keywords=[keyword], servicetype="tap")
    except Exception as exc:
        raise ServiceError(f"IVOA Registry search failed: {exc}", transient=True) from exc

    services: list[DiscoveredService] = []
    for rec in records:
        try:
            access_url = rec.access_url
        except Exception:  # some records list several or no interfaces
            access_url = None
        services.append(
            DiscoveredService(
                ivoid=str(rec.ivoid),
                title=str(rec.res_title),
                access_url=access_url,
                description=str(getattr(rec, "res_description", "") or "")[:500],
            )
        )
        if len(services) >= max_results:
            break
    return services
