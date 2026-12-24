"""Result container returned by :meth:`skyquery_vo.SkyQuery.cone_search`."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from astropy.table import Table

from .coordinates import Target
from .export import export_table, write_bundle
from .provenance import ProvenanceRecord
from .queries import ConeQuery
from .registry import CatalogueSpec
from .validation import ValidationReport

__all__ = ["QueryResult"]


@dataclass
class QueryResult:
    """The outcome of one catalogue query.

    Attributes
    ----------
    table : astropy.table.Table
        Returned sources with units, masks and column metadata.  The probe
        row (see :mod:`skyquery_vo.queries`) has already been removed.
    query : ConeQuery
        The query as sent, including the exact ADQL.
    target : Target
        The resolved search centre.
    catalogue : CatalogueSpec
        The catalogue queried.
    validation_report : ValidationReport
        Completeness and data-quality assessment.
    provenance : ProvenanceRecord
        Machine-readable provenance.
    """

    table: Table
    query: ConeQuery
    target: Target
    catalogue: CatalogueSpec
    validation_report: ValidationReport
    provenance: ProvenanceRecord

    def __len__(self) -> int:
        return len(self.table)

    @property
    def adql(self) -> str:
        """The exact ADQL text sent to the service."""
        return self.query.adql

    @property
    def status(self) -> str:
        """Validation status value, e.g. ``"complete"`` or ``"truncated"``."""
        return self.validation_report.status.value

    def summary(self) -> str:
        """A short human-readable summary of the query and its result."""
        t = self.table
        r = self.validation_report
        lines = [
            f"Target     : {self.target}",
            f"Radius     : {self.query.radius_deg:g} deg ({self.query.radius_deg * 60:.2f} arcmin)",
            f"Catalogue  : {self.catalogue.title} [{self.catalogue.table}]",
            f"Service    : {self.catalogue.service_url}",
            f"Rows       : {len(t)} (limit {self.query.limit})",
            f"Status     : {r.status.value}",
            f"Wall time  : {self.provenance.execution.get('wall_clock_seconds', float('nan')):.2f} s "
            "(includes network transfer)",
        ]
        g = self.catalogue.column("g_mag")
        if g is not None and g.name in t.colnames and len(t):
            vals: np.ndarray = np.ma.compressed(np.ma.asarray(t[g.name], dtype=float))
            vals = vals[np.isfinite(vals)]
            if vals.size:
                lines.append(f"G range    : {vals.min():.2f} .. {vals.max():.2f} mag (apparent)")
        for key in ("parallax", "bp_mag", "rp_mag"):
            c = self.catalogue.column(key)
            if c is not None and c.name in r.missing_values:
                lines.append(f"No {c.name:<16}: {r.missing_values[c.name]} rows")
        return "\n".join(lines)

    def export(self, path: str | Path, format: str | None = None) -> Path:
        """Export the result table (VOTable, FITS, ECSV or CSV).

        VOTable exports also carry INFO elements naming the query id,
        service and citation.
        """
        infos = None
        fmt = (format or Path(path).suffix.lstrip(".")).lower()
        if fmt in ("votable", "vot", "xml"):
            infos = {
                "skyquery_query_id": self.provenance.query_id,
                "skyquery_service": self.catalogue.service_url,
                "skyquery_validation_status": self.status,
                "citation": "; ".join(self.provenance.citations),
            }
        coosys = None
        if infos is not None:
            spec = self.catalogue
            coosys = ("ICRS", spec.epoch, (spec.ra_column, spec.dec_column))
        return export_table(self.table, path, format=format, infos=infos, coosys=coosys)

    def save_provenance(self, path: str | Path) -> Path:
        """Write the provenance record as JSON."""
        return self.provenance.save(path)

    def save_validation_report(self, path: str | Path) -> Path:
        p = Path(path)
        p.write_text(
            json.dumps(self.validation_report.to_dict(), indent=2) + "\n", encoding="utf-8", newline="\n"
        )
        return p

    def save_bundle(self, path: str | Path) -> Path:
        """Write a reproducibility bundle (``.zip`` or directory).

        The bundle contains ``results.vot``, ``results.csv``,
        ``results.fits``, ``query.adql``, ``provenance.json``,
        ``validation_report.json``, ``reproduce.py``, ``README.txt`` and
        ``SHA256SUMS``.
        """
        return write_bundle(
            self.table, self.provenance, self.validation_report.to_dict(), path, adql=self.adql
        )

    def to_records(self, *, max_rows: int | None = None) -> list[dict[str, Any]]:
        """Rows as JSON-safe dictionaries.

        Integer identifiers are converted to **strings** so that 64-bit Gaia
        ``source_id`` values survive JavaScript's 53-bit number precision.
        Masked or NaN values become ``None``.
        """
        t = self.table if max_rows is None else self.table[:max_rows]
        id_col = self.catalogue.id_column
        out: list[dict[str, Any]] = []
        cols = {name: t[name] for name in t.colnames}
        for i in range(len(t)):
            row: dict[str, Any] = {}
            for name, col in cols.items():
                v = col[i]
                if v is np.ma.masked or (np.ma.is_masked(v)):
                    row[name] = None
                    continue
                if name == id_col:
                    row[name] = str(int(v))
                elif isinstance(v, (np.floating, float)):
                    fv = float(v)
                    row[name] = fv if np.isfinite(fv) else None
                elif isinstance(v, (np.integer, int)):
                    row[name] = int(v)
                elif isinstance(v, (bytes, np.bytes_)):
                    row[name] = v.decode("utf-8", "replace")
                elif isinstance(v, (np.bool_, bool)):
                    row[name] = bool(v)
                else:
                    row[name] = str(v)
            out.append(row)
        return out
