"""High-level client: :class:`SkyQuery`.

The client composes the smaller modules into the research workflow
*resolve target -> build ADQL -> run on a TAP service via PyVO -> validate
-> record provenance*.  Everything below this class is usable on its own.
"""

from __future__ import annotations

import logging
import time
import warnings
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from threading import Lock
from typing import Any

import astropy.units as u
from astropy.coordinates import SkyCoord
from astropy.table import Table

from ._http import TimeoutSession, translate_exception, with_retries
from .coordinates import DEFAULT_MAX_RADIUS, Target, parse_radius, target_from_input
from .exceptions import InvalidInputError, QueryExecutionError, ServiceError
from .models import QueryResult
from .provenance import ProvenanceRecord, default_notes, identifier_checksum, software_versions
from .queries import SEPARATION_COLUMN, ConeQuery, _ident, build_cone_query
from .registry import CatalogueSpec, discover_tap_services, get_catalogue, list_catalogues
from .validation import ValidationReport, validate_result

logger = logging.getLogger("skyquery_vo")

__all__ = ["AsyncConeSearch", "ServiceLimits", "SkyQuery"]

ServiceFactory = Callable[[str, Any], Any]


def _default_service_factory(url: str, session: Any) -> Any:
    import pyvo

    return pyvo.dal.TAPService(url, session=session)


@dataclass(frozen=True)
class ServiceLimits:
    """Output limits and capabilities advertised by a TAP service (VOSI)."""

    url: str
    maxrec_default: int | None
    hardlimit: int | None
    languages: list[str]
    upload_methods: list[str]
    async_execution_duration: float | None
    available: bool | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "url": self.url,
            "maxrec_default": self.maxrec_default,
            "hardlimit": self.hardlimit,
            "languages": self.languages,
            "upload_methods": self.upload_methods,
            "async_execution_duration": self.async_execution_duration,
            "available": self.available,
        }


def _annotate_separation(table: Table) -> None:
    """Give the computed ADQL ``DISTANCE`` column its unit (degrees) and a description."""
    if SEPARATION_COLUMN in table.colnames:
        col = table[SEPARATION_COLUMN]
        if col.unit is None:
            col.unit = u.deg
        if not col.description:
            col.description = "Angular separation from the cone centre (ADQL DISTANCE)"
        col.meta.setdefault("ucd", "pos.angDistance")


class SkyQuery:
    """Discover, query and validate astronomical catalogues on VO services.

    Parameters
    ----------
    timeout : float
        Timeout in seconds for each HTTP request (connect and read).
    retries : int
        Retries for transient failures (timeouts, HTTP 429/502/503/504).
    async_row_threshold : int
        Queries whose row limit exceeds this run as asynchronous UWS jobs
        when ``mode="auto"``.
    async_timeout : float
        Maximum seconds to wait for an asynchronous job to finish.
    max_radius : Quantity
        Largest permitted cone radius.
    cache_size : int
        Number of query results kept in a bounded in-memory LRU cache
        (``0`` disables caching).
    fetch_limits : bool
        Read each service's VOSI capabilities once to learn its hard limit.
    service_factory : callable, optional
        ``factory(url, session)`` returning a :class:`pyvo.dal.TAPService`
        -like object; used to inject test doubles.

    Examples
    --------
    >>> from skyquery_vo import SkyQuery
    >>> import astropy.units as u
    >>> client = SkyQuery()                                    # doctest: +SKIP
    >>> target = client.resolve_target("Pleiades")             # doctest: +SKIP
    >>> results = client.cone_search(target, 0.1 * u.deg)      # doctest: +SKIP
    >>> print(results.validation_report.status)                # doctest: +SKIP
    """

    def __init__(
        self,
        *,
        timeout: float = 60.0,
        retries: int = 2,
        async_row_threshold: int = 20_000,
        async_timeout: float = 600.0,
        max_radius: u.Quantity = DEFAULT_MAX_RADIUS,
        cache_size: int = 32,
        fetch_limits: bool = True,
        service_factory: ServiceFactory | None = None,
        session: Any | None = None,
    ) -> None:
        if timeout <= 0:
            raise InvalidInputError("timeout must be positive")
        self.timeout = float(timeout)
        self.retries = int(retries)
        self.async_row_threshold = int(async_row_threshold)
        self.async_timeout = float(async_timeout)
        self.max_radius = max_radius
        self.fetch_limits = fetch_limits
        self._session = session or TimeoutSession(self.timeout)
        self._factory = service_factory or _default_service_factory
        self._services: dict[str, Any] = {}
        self._limits: dict[str, ServiceLimits | None] = {}
        self._cache: OrderedDict[tuple[Any, ...], QueryResult] = OrderedDict()
        self._cache_size = int(cache_size)
        self._lock = Lock()

    # ------------------------------------------------------------------ #
    # Discovery and inspection
    # ------------------------------------------------------------------ #

    @staticmethod
    def catalogues() -> list[CatalogueSpec]:
        """The curated catalogues this client can query."""
        return list_catalogues()

    def service(self, catalogue: str | CatalogueSpec) -> Any:
        """Return the (cached) PyVO TAP service object for a catalogue."""
        spec = get_catalogue(catalogue)
        with self._lock:
            if spec.service_url not in self._services:
                self._services[spec.service_url] = self._factory(spec.service_url, self._session)
            return self._services[spec.service_url]

    def service_limits(
        self, catalogue: str | CatalogueSpec, *, refresh: bool = False
    ) -> ServiceLimits | None:
        """Read MAXREC default, hard limit and capabilities via VOSI.

        Returns ``None`` (and logs a warning) if the capabilities document
        cannot be retrieved; queries still run in that case.
        """
        spec = get_catalogue(catalogue)
        if not refresh and spec.service_url in self._limits:
            return self._limits[spec.service_url]
        svc = self.service(spec)
        limits: ServiceLimits | None
        try:

            def _read() -> ServiceLimits:
                cap = svc.get_tap_capability()

                def _int(fn: Callable[[], Any]) -> int | None:
                    try:
                        v = fn()
                        return int(v) if v is not None else None
                    except Exception:
                        return None

                langs: list[str] = []
                for lang in getattr(cap, "languages", []) or []:
                    name = getattr(lang, "name", None)
                    for ver in getattr(lang, "versions", []) or []:
                        langs.append(f"{name}-{getattr(ver, 'content', '') or ''}".rstrip("-"))
                    if not getattr(lang, "versions", None) and name:
                        langs.append(str(name))
                uploads = [str(getattr(m, "ivo_id", m)) for m in (getattr(cap, "uploadmethods", []) or [])]
                duration = None
                try:
                    ed = cap.get_executionduration("async")
                    duration = float(ed.default) if ed is not None and ed.default else None
                except Exception:
                    duration = None
                return ServiceLimits(
                    url=spec.service_url,
                    maxrec_default=_int(lambda: svc.maxrec),
                    hardlimit=_int(lambda: svc.hardlimit),
                    languages=langs,
                    upload_methods=uploads,
                    async_execution_duration=duration,
                    available=None,
                )

            limits = with_retries(_read, retries=self.retries, url=spec.service_url)
        except ServiceError as exc:
            logger.warning("Could not read capabilities of %s: %s", spec.service_url, exc)
            limits = None
        self._limits[spec.service_url] = limits
        return limits

    def describe_table(self, catalogue: str | CatalogueSpec) -> Table:
        """Column metadata of the catalogue table, read from ``TAP_SCHEMA``.

        Only the one table's rows of ``TAP_SCHEMA.columns`` are requested,
        which is far cheaper than downloading the whole tableset.
        """
        spec = get_catalogue(catalogue)
        # The table name comes from the curated registry and is checked to be a
        # plain ADQL identifier, so it cannot carry quotes or SQL.
        table_name = _ident(spec.table)
        select = "SELECT column_name, datatype, unit, ucd, description FROM TAP_SCHEMA.columns"
        adql = f"{select} WHERE table_name = '{table_name}'"
        svc = self.service(spec)
        res = with_retries(
            lambda: svc.run_sync(adql, maxrec=2000), retries=self.retries, url=spec.service_url
        )
        return res.to_table()

    def verify_schema(self, catalogue: str | CatalogueSpec) -> dict[str, Any]:
        """Compare the registry's column expectations with ``TAP_SCHEMA``.

        Returns a dictionary with ``present``, ``missing`` and
        ``unit_mismatches`` entries.
        """
        spec = get_catalogue(catalogue)
        cols = self.describe_table(spec)
        remote = {str(r["column_name"]).lower(): r for r in cols}
        present, missing, mismatched = [], [], []
        for c in spec.columns:
            row = remote.get(c.name.lower())
            if row is None:
                missing.append(c.name)
                continue
            present.append(c.name)
            unit = row["unit"]
            unit = None if unit is None or str(unit).strip() in ("", "--") else str(unit).strip()
            if (unit or None) != (c.unit or None):
                try:
                    same = unit is not None and c.unit is not None and u.Unit(unit) == u.Unit(c.unit)
                except ValueError:
                    same = False
                if not same:
                    mismatched.append({"column": c.name, "expected": c.unit, "service": unit})
        return {
            "catalogue": spec.id,
            "table": spec.table,
            "service_url": spec.service_url,
            "present": present,
            "missing": missing,
            "unit_mismatches": mismatched,
            "remote_column_count": len(remote),
        }

    @staticmethod
    def discover_services(keyword: str, *, max_results: int = 20) -> list[Any]:
        """Search the IVOA Registry for TAP services matching ``keyword``."""
        return discover_tap_services(keyword, max_results=max_results)

    # ------------------------------------------------------------------ #
    # Targets
    # ------------------------------------------------------------------ #

    def resolve_target(self, target: str | SkyCoord | Target | tuple[Any, Any]) -> Target:
        """Resolve a name, coordinate string, ``(ra, dec)`` or SkyCoord to a :class:`Target`."""
        return target_from_input(target, timeout=min(self.timeout, 30.0))

    # ------------------------------------------------------------------ #
    # Queries
    # ------------------------------------------------------------------ #

    def build_query(
        self,
        target: str | SkyCoord | Target | tuple[Any, Any],
        radius: u.Quantity | float | str,
        catalogue: str | CatalogueSpec = "gaia_dr3",
        *,
        limit: int | None = None,
        columns: list[str] | None = None,
        mag_limit: float | None = None,
        order_by_distance: bool = True,
    ) -> ConeQuery:
        """Validate inputs and build the cone-search ADQL without running it.

        Takes the same arguments as :meth:`cone_search`. A target name is
        resolved (this contacts CDS Sesame); coordinates are not.

        Returns
        -------
        ConeQuery
            ``query.adql`` is the exact text :meth:`cone_search` would send.

        Examples
        --------
        >>> q = SkyQuery().build_query((56.75, 24.1167), 0.1, limit=100)
        >>> q.adql.splitlines()[0]
        'SELECT TOP 101'
        """
        return self._prepare(
            target,
            radius,
            catalogue,
            limit=limit,
            columns=columns,
            mag_limit=mag_limit,
            order_by_distance=order_by_distance,
        )[2]

    def _prepare(
        self,
        target: str | SkyCoord | Target | tuple[Any, Any],
        radius: u.Quantity | float | str,
        catalogue: str | CatalogueSpec = "gaia_dr3",
        *,
        limit: int | None = None,
        columns: list[str] | None = None,
        mag_limit: float | None = None,
        order_by_distance: bool = True,
    ) -> tuple[Target, CatalogueSpec, ConeQuery]:
        tgt = self.resolve_target(target)
        spec = get_catalogue(catalogue)
        radius_q = parse_radius(radius, max_radius=self.max_radius)
        query = build_cone_query(
            spec,
            tgt.ra_deg,
            tgt.dec_deg,
            radius_q,
            limit=limit,
            columns=columns,
            mag_limit=mag_limit,
            order_by_distance=order_by_distance,
        )
        return tgt, spec, query

    def cone_search(
        self,
        target: str | SkyCoord | Target | tuple[Any, Any],
        radius: u.Quantity | float | str,
        catalogue: str | CatalogueSpec = "gaia_dr3",
        *,
        limit: int | None = None,
        columns: list[str] | None = None,
        mag_limit: float | None = None,
        order_by_distance: bool = True,
        mode: str = "auto",
        use_cache: bool = True,
    ) -> QueryResult:
        """Run a bounded cone search and validate the result.

        Parameters
        ----------
        target : str, SkyCoord, Target or (ra, dec)
            Search centre: an object name (resolved with CDS Sesame), a
            coordinate string, an ICRS ``(ra, dec)`` pair in degrees, or a
            :class:`~astropy.coordinates.SkyCoord` in any frame.
        radius : Quantity, float or str
            Cone radius; floats are degrees (``0.1``), strings may have
            units (``"6 arcmin"``).
        catalogue : str
            Catalogue id from :func:`skyquery_vo.list_catalogues`.
        limit : int, optional
            Maximum number of rows (default: the catalogue's default limit).
        columns : list of str, optional
            Subset of logical column keys; identifier and position are always
            included.
        mag_limit : float, optional
            Faint G-magnitude limit.
        order_by_distance : bool
            Return the sources nearest the centre first (deterministic with
            a row limit).
        mode : {"auto", "sync", "async"}
            TAP execution mode.  ``"auto"`` uses async for limits above
            ``async_row_threshold``.
        use_cache : bool
            Return an identical earlier result from the in-memory cache.

        Returns
        -------
        QueryResult

        Raises
        ------
        InvalidInputError
            For invalid targets, radii, limits or columns.
        TargetResolutionError
            If a name cannot be resolved.
        ServiceError
            If the service fails (subclasses distinguish timeouts, query
            errors and malformed responses).  Failures are never replaced by
            cached or synthetic data.
        """
        if mode not in ("auto", "sync", "async"):
            raise InvalidInputError("mode must be 'auto', 'sync' or 'async'")
        tgt, spec, query = self._prepare(
            target,
            radius,
            catalogue,
            limit=limit,
            columns=columns,
            mag_limit=mag_limit,
            order_by_distance=order_by_distance,
        )
        exec_mode = mode
        if mode == "auto":
            exec_mode = "async" if query.limit > self.async_row_threshold else "sync"

        key = (spec.service_url, query.adql, query.probe_limit)
        if use_cache and self._cache_size:
            with self._lock:
                hit = self._cache.get(key)
                if hit is not None:
                    self._cache.move_to_end(key)
                    logger.info("Cache hit for query %s", hit.provenance.query_id)
                    return hit

        result = self._execute(tgt, spec, query, exec_mode)

        if self._cache_size:
            with self._lock:
                self._cache[key] = result
                while len(self._cache) > self._cache_size:
                    self._cache.popitem(last=False)
        return result

    def submit_cone_search(
        self,
        target: str | SkyCoord | Target | tuple[Any, Any],
        radius: u.Quantity | float | str,
        catalogue: str | CatalogueSpec = "gaia_dr3",
        **kwargs: Any,
    ) -> AsyncConeSearch:
        """Submit a cone search as an asynchronous TAP (UWS) job and return a handle.

        The job is created and started; poll :attr:`AsyncConeSearch.phase`,
        call :meth:`AsyncConeSearch.wait`, :meth:`AsyncConeSearch.result` or
        :meth:`AsyncConeSearch.cancel`.
        """
        tgt, spec, query = self._prepare(target, radius, catalogue, **kwargs)
        svc = self.service(spec)
        job = with_retries(
            lambda: svc.submit_job(query.adql, maxrec=query.probe_limit),
            retries=self.retries,
            url=spec.service_url,
        )
        with_retries(job.run, retries=self.retries, url=spec.service_url)
        return AsyncConeSearch(self, tgt, spec, query, job)

    # ------------------------------------------------------------------ #

    def _execute(self, tgt: Target, spec: CatalogueSpec, query: ConeQuery, mode: str) -> QueryResult:
        svc = self.service(spec)
        limits = self.service_limits(spec) if self.fetch_limits else None
        query_id = ProvenanceRecord.new_id()
        started = ProvenanceRecord.now()
        logger.info(
            "Query %s: %s cone r=%.4f deg on %s (%s)",
            query_id,
            spec.id,
            query.radius_deg,
            spec.service_url,
            mode,
        )

        t0 = time.perf_counter()
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            if mode == "sync":
                tap_result = with_retries(
                    lambda: svc.run_sync(query.adql, maxrec=query.probe_limit),
                    retries=self.retries,
                    url=spec.service_url,
                )
                job_info: dict[str, Any] = {"mode": "sync"}
            else:
                tap_result, job_info = self._run_async_job(svc, spec, query)
            t_net = time.perf_counter() - t0
            raw_table = tap_result.to_table()
        elapsed = time.perf_counter() - t0
        votable = getattr(tap_result, "votable", None)

        table, report = validate_result(
            raw_table,
            query=query,
            spec=spec,
            votable=votable,
            caught_warnings=caught,
            maxrec=query.probe_limit,
            hardlimit=limits.hardlimit if limits else None,
        )
        _annotate_separation(table)
        table.meta["skyquery_query_id"] = query_id
        provenance = self._provenance(
            query_id,
            started,
            tgt,
            spec,
            query,
            table,
            report,
            elapsed,
            t_net,
            job_info,
            limits,
        )
        return QueryResult(
            table=table,
            query=query,
            target=tgt,
            catalogue=spec,
            validation_report=report,
            provenance=provenance,
        )

    def _run_async_job(self, svc: Any, spec: CatalogueSpec, query: ConeQuery) -> tuple[Any, dict[str, Any]]:
        job = with_retries(
            lambda: svc.submit_job(query.adql, maxrec=query.probe_limit),
            retries=self.retries,
            url=spec.service_url,
        )
        info: dict[str, Any] = {"mode": "async", "job_url": getattr(job, "url", None)}
        try:
            with_retries(job.run, retries=self.retries, url=spec.service_url)
            job.wait(timeout=self.async_timeout)
            info["final_phase"] = job.phase
            if job.phase != "COMPLETED":
                try:
                    job.raise_if_error()
                except Exception as exc:
                    raise QueryExecutionError(
                        f"Async job ended in phase {job.phase}: {exc}", url=info["job_url"]
                    ) from exc
                raise QueryExecutionError(f"Async job ended in phase {job.phase}", url=info["job_url"])
            result = with_retries(job.fetch_result, retries=self.retries, url=info["job_url"])
            return result, info
        except Exception as exc:
            raise translate_exception(exc, info.get("job_url")) from exc
        finally:
            try:
                job.delete()
            except Exception:  # deletion is courtesy; the service will expire the job
                logger.debug("Could not delete job %s", info.get("job_url"))

    def _provenance(
        self,
        query_id: str,
        started: str,
        tgt: Target,
        spec: CatalogueSpec,
        query: ConeQuery,
        table: Table,
        report: ValidationReport,
        elapsed: float,
        t_net: float,
        job_info: dict[str, Any],
        limits: ServiceLimits | None,
    ) -> ProvenanceRecord:
        rep = report.to_dict()
        return ProvenanceRecord(
            query_id=query_id,
            timestamp_utc=started,
            target=tgt.to_dict(),
            search_radius={"value": query.radius_deg, "unit": "deg", "arcmin": query.radius_deg * 60},
            catalogue={
                "id": spec.id,
                "title": spec.title,
                "data_release": spec.data_release,
                "table": spec.table,
                "provider": spec.provider,
                "epoch": spec.epoch,
                "reference_url": spec.reference_url,
                "columns": [
                    {
                        "name": name,
                        "unit": str(table[name].unit) if table[name].unit is not None else None,
                        "ucd": table[name].meta.get("ucd"),
                        "description": table[name].description,
                    }
                    for name in table.colnames
                ],
            },
            service={
                "url": spec.service_url,
                "protocol": "IVOA TAP 1.1 (via PyVO)",
                "query_language": "ADQL-2.0",
                "limits": limits.to_dict() if limits else None,
            },
            adql=query.adql,
            query_parameters={
                **{k: v for k, v in query.to_dict().items() if k != "adql"},
                "maxrec": query.probe_limit,
            },
            execution={
                **job_info,
                "started_utc": started,
                "wall_clock_seconds": round(elapsed, 4),
                "request_seconds": round(t_net, 4),
                "timing_note": "Wall-clock time measured by the client; includes network "
                "latency and transfer, not only server execution.",
            },
            result={
                "row_count": len(table),
                "user_limit": query.limit,
                "identifier_column": spec.id_column,
                "identifier_sha256": identifier_checksum(table, spec.id_column),
            },
            validation=rep,
            software=software_versions(),
            citations=[c.strip() for c in spec.citation.split(";")],
            acknowledgement=spec.acknowledgement,
            notes=default_notes(),
        )


class AsyncConeSearch:
    """Handle for an asynchronous cone search running as a UWS job."""

    def __init__(
        self, client: SkyQuery, target: Target, spec: CatalogueSpec, query: ConeQuery, job: Any
    ) -> None:
        self._client = client
        self.target = target
        self.catalogue = spec
        self.query = query
        self.job = job
        self.submitted_utc = ProvenanceRecord.now()
        self._t0 = time.perf_counter()

    @property
    def job_url(self) -> str | None:
        return getattr(self.job, "url", None)

    @property
    def phase(self) -> str:
        """Current UWS phase (``QUEUED``, ``EXECUTING``, ``COMPLETED``, ``ERROR``, ``ABORTED``...)."""
        return str(with_retries(lambda: self.job.phase, retries=self._client.retries, url=self.job_url))

    def wait(self, timeout: float | None = None) -> str:
        """Block until the job leaves the active phases; return the final phase."""
        self.job.wait(timeout=timeout or self._client.async_timeout)
        return self.phase

    def cancel(self) -> None:
        """Abort the job (UWS ``PHASE=ABORT``) and delete it from the service."""
        try:
            self.job.abort()
        finally:
            try:
                self.job.delete()
            except Exception:
                logger.debug("Could not delete job %s", self.job_url)

    def result(self) -> QueryResult:
        """Fetch, validate and return the result of a completed job."""
        phase = self.wait()
        if phase != "COMPLETED":
            try:
                self.job.raise_if_error()
            except Exception as exc:
                raise QueryExecutionError(
                    f"Async job ended in phase {phase}: {exc}", url=self.job_url
                ) from exc
            raise QueryExecutionError(f"Async job ended in phase {phase}", url=self.job_url)
        c = self._client
        limits = c.service_limits(self.catalogue) if c.fetch_limits else None
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            res = with_retries(self.job.fetch_result, retries=c.retries, url=self.job_url)
            raw = res.to_table()
        elapsed = time.perf_counter() - self._t0
        _annotate_separation(raw)
        table, report = validate_result(
            raw,
            query=self.query,
            spec=self.catalogue,
            votable=getattr(res, "votable", None),
            caught_warnings=caught,
            maxrec=self.query.probe_limit,
            hardlimit=limits.hardlimit if limits else None,
        )
        qid = ProvenanceRecord.new_id()
        prov = c._provenance(
            qid,
            self.submitted_utc,
            self.target,
            self.catalogue,
            self.query,
            table,
            report,
            elapsed,
            elapsed,
            {"mode": "async", "job_url": self.job_url, "final_phase": phase},
            limits,
        )
        try:
            self.job.delete()
        except Exception:
            logger.debug("Could not delete job %s", self.job_url)
        return QueryResult(
            table=table,
            query=self.query,
            target=self.target,
            catalogue=self.catalogue,
            validation_report=report,
            provenance=prov,
        )
