"""SkyQuery VO: a reproducible Virtual Observatory client for astronomical data discovery.

SkyQuery VO builds on PyVO (IVOA protocol access) and Astropy (units,
coordinates, tables, VOTable/FITS I/O).  It adds a research workflow on
top: curated catalogue definitions, safe ADQL cone-search generation,
query-completeness validation, provenance records and reproducibility
bundles.

Examples
--------
>>> from skyquery_vo import SkyQuery
>>> import astropy.units as u
>>> client = SkyQuery()                                              # doctest: +SKIP
>>> target = client.resolve_target("Pleiades")                       # doctest: +SKIP
>>> results = client.cone_search(target=target, radius=0.1 * u.deg,
...                              catalogue="gaia_dr3")               # doctest: +SKIP
>>> print(results.summary())                                         # doctest: +SKIP
>>> print(results.validation_report)                                 # doctest: +SKIP
>>> results.export("pleiades.vot", format="votable")                 # doctest: +SKIP
>>> results.save_provenance("provenance.json")                       # doctest: +SKIP
"""

from ._version import __version__
from .client import AsyncConeSearch, ServiceLimits, SkyQuery
from .coordinates import Target, parse_coordinates, parse_radius, resolve_name
from .exceptions import (
    CoordinateError,
    ExportError,
    InvalidInputError,
    MalformedResponseError,
    QueryExecutionError,
    ServiceError,
    ServiceTimeoutError,
    SkyQueryError,
    TargetResolutionError,
    UnknownCatalogueError,
)
from .export import export_table, write_bundle
from .models import QueryResult
from .provenance import ProvenanceRecord
from .queries import ConeQuery, build_cone_query
from .registry import CATALOGUES, CatalogueSpec, ColumnSpec, get_catalogue, list_catalogues
from .validation import CompletenessStatus, ValidationReport, validate_result

__all__ = [
    "CATALOGUES",
    "AsyncConeSearch",
    "CatalogueSpec",
    "ColumnSpec",
    "CompletenessStatus",
    "ConeQuery",
    "CoordinateError",
    "ExportError",
    "InvalidInputError",
    "MalformedResponseError",
    "ProvenanceRecord",
    "QueryExecutionError",
    "QueryResult",
    "ServiceError",
    "ServiceLimits",
    "ServiceTimeoutError",
    "SkyQuery",
    "SkyQueryError",
    "Target",
    "TargetResolutionError",
    "UnknownCatalogueError",
    "ValidationReport",
    "__version__",
    "build_cone_query",
    "export_table",
    "get_catalogue",
    "list_catalogues",
    "parse_coordinates",
    "parse_radius",
    "resolve_name",
    "validate_result",
    "write_bundle",
]
