"""Bridge between HTTP requests and the :mod:`skyquery_vo` library."""

from __future__ import annotations

import logging
from typing import Any

import astropy.units as u

from skyquery_vo import QueryResult, SkyQuery, Target, get_catalogue
from skyquery_vo.exceptions import InvalidInputError

from ..config import Settings
from ..schemas import ConeSearchRequest
from .store import ResultStore

logger = logging.getLogger("skyquery_vo.api")


class QueryService:
    """Runs validated cone searches on curated catalogues only.

    The API never accepts ADQL, table names or service URLs from clients;
    it maps a small set of numeric parameters onto the library's query
    builder.  This keeps it from becoming an open ADQL or URL proxy.
    """

    def __init__(self, settings: Settings, client: SkyQuery | None = None) -> None:
        self.settings = settings
        self.client = client or SkyQuery(
            timeout=settings.service_timeout,
            retries=settings.service_retries,
            max_radius=settings.max_radius_arcmin * u.arcmin,
        )
        self.store = ResultStore(settings.result_store_size, settings.result_ttl_seconds)

    def resolve(self, name: str) -> Target:
        return self.client.resolve_target(name)

    def cone_search(self, req: ConeSearchRequest) -> QueryResult:
        spec = get_catalogue(req.catalogue)
        if req.limit > self.settings.max_rows:
            raise InvalidInputError(
                f"limit {req.limit} exceeds this server's maximum of {self.settings.max_rows} rows."
            )
        if req.radius_arcmin > self.settings.max_radius_arcmin:
            raise InvalidInputError(
                f"radius {req.radius_arcmin} arcmin exceeds this server's maximum of "
                f"{self.settings.max_radius_arcmin} arcmin."
            )
        target: Any = (req.ra, req.dec) if req.ra is not None and req.dec is not None else req.target
        result = self.client.cone_search(
            target,
            req.radius_arcmin * u.arcmin,
            spec.id,
            limit=req.limit,
            mag_limit=req.mag_limit,
            mode=req.mode,
        )
        self.store.put(result)
        logger.info(
            "query %s catalogue=%s rows=%d status=%s",
            result.provenance.query_id,
            spec.id,
            len(result),
            result.status,
        )
        return result


_KINDS = {"f": "float", "i": "int", "u": "int", "b": "bool"}


def serialise(result: QueryResult) -> dict[str, Any]:
    """Build the JSON body of a cone-search response."""
    table = result.table
    columns = [
        {
            "name": name,
            "unit": str(table[name].unit) if table[name].unit is not None else None,
            "ucd": table[name].meta.get("ucd"),
            "description": table[name].description,
            # identifiers are sent as strings, see QueryResult.to_records
            "datatype": "string"
            if name == result.catalogue.id_column
            else _KINDS.get(table[name].dtype.kind, "string"),
        }
        for name in table.colnames
    ]
    return {
        "query_id": result.provenance.query_id,
        "target": result.target.to_dict(),
        "catalogue": result.catalogue.to_dict(),
        "adql": result.adql,
        "columns": columns,
        "rows": result.to_records(),
        "validation": result.validation_report.to_dict(),
        "provenance": result.provenance.to_dict(),
    }
