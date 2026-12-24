"""Export of result tables and reproducibility bundles.

Format trade-offs (verified by ``tests/integration/test_export_roundtrip.py``):

========  ======  =====  ======  ===========  ==========================
Format    Units   UCDs   Descr.  Null values  Notes
========  ======  =====  ======  ===========  ==========================
VOTable   yes     yes    yes     yes          IVOA standard; TOPCAT/Aladin
FITS      yes     no     no      yes          Binary table; TUNITn kept
ECSV      yes     yes*   yes     yes          Astropy text format (*meta)
CSV       no      no     no      empty cell   Lowest common denominator
========  ======  =====  ======  ===========  ==========================

CSV loses all metadata.  SkyQuery therefore always writes the VOTable
alongside it in bundles and documents the units in ``README.txt``.
"""

from __future__ import annotations

import json
import shutil
import tempfile
import zipfile
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import numpy as np
from astropy.io.votable import from_table
from astropy.io.votable.tree import CooSys, Info
from astropy.table import Table

from .exceptions import ExportError
from .provenance import ProvenanceRecord, sha256_file

__all__ = ["EXPORT_FORMATS", "export_table", "render_reproduce_script", "write_bundle"]

EXPORT_FORMATS = {
    "votable": ".vot",
    "fits": ".fits",
    "csv": ".csv",
    "ecsv": ".ecsv",
}


def _infer_format(path: Path, fmt: str | None) -> str:
    if fmt:
        fmt = fmt.lower()
        if fmt in ("vot", "xml"):
            fmt = "votable"
        if fmt not in EXPORT_FORMATS:
            raise ExportError(f"Unsupported export format {fmt!r}; use one of {sorted(EXPORT_FORMATS)}.")
        return fmt
    suffix = path.suffix.lower()
    for name, ext in EXPORT_FORMATS.items():
        if suffix == ext or (name == "votable" and suffix in (".xml", ".votable")):
            return name
    if suffix in (".fit", ".fts"):
        return "fits"
    raise ExportError(f"Cannot infer export format from {path.name!r}; pass format=.")


def _scalar_meta(meta: Mapping[str, Any]) -> dict[str, Any]:
    """Reduce table metadata to FITS-header-safe scalar entries."""
    out: dict[str, Any] = {}
    for key, value in meta.items():
        if isinstance(value, (str, int, float, bool, np.integer, np.floating)):
            k = str(key).upper()[:8] if len(str(key)) > 8 else str(key).upper()
            v = value if not isinstance(value, str) else value[:68]
            out[k] = v
    return out


def export_table(
    table: Table,
    path: str | Path,
    *,
    format: str | None = None,
    overwrite: bool = True,
    infos: Mapping[str, str] | None = None,
    coosys: tuple[str, str | None, tuple[str, str]] | None = None,
) -> Path:
    """Write ``table`` to ``path`` in VOTable, FITS, ECSV or CSV format.

    Parameters
    ----------
    table : astropy.table.Table
        Table to write; units, masks and column metadata are preserved
        where the format allows.
    path : str or Path
        Output file.  The format is inferred from the suffix unless given.
    format : {"votable", "fits", "ecsv", "csv"}, optional
        Explicit format.
    overwrite : bool
        Replace an existing file.
    infos : mapping, optional
        For VOTable only: extra ``INFO`` elements (name -> value) written to
        the RESOURCE, e.g. the query identifier and ADQL.  These describe the
        *export*; SkyQuery never writes a ``QUERY_STATUS`` INFO of its own.
    coosys : (system, epoch, (ra_column, dec_column)), optional
        For VOTable only: write a ``COOSYS`` element (e.g. ``("ICRS",
        "J2016.0", ("ra", "dec"))``) and reference it from the position
        columns, so the coordinate frame and epoch travel with the file.

    Returns
    -------
    Path
    """
    p = Path(path)
    fmt = _infer_format(p, format)
    if p.exists() and not overwrite:
        raise ExportError(f"{p} exists and overwrite=False.")
    try:
        if fmt == "votable":
            vot = from_table(table)
            resource = vot.resources[0]
            resource.type = "results"
            if coosys is not None:
                system, epoch, (ra_col, dec_col) = coosys
                cs = CooSys(ID="skyquery-coosys", system=system, epoch=epoch)
                resource.coordinate_systems.append(cs)
                for f in resource.tables[0].fields:
                    if f.name in (ra_col, dec_col):
                        f.ref = cs.ID
            for name, value in (infos or {}).items():
                info = Info(name=name, value=str(value)[:2000])
                resource.infos.append(info)
            vot.to_xml(str(p))
        elif fmt == "fits":
            t = table.copy(copy_data=False)
            t.meta = _scalar_meta(table.meta)
            for col in t.itercols():
                col.meta = {}
            t.write(p, format="fits", overwrite=True)
        elif fmt == "ecsv":
            table.write(p, format="ascii.ecsv", overwrite=True)
        else:
            table.write(p, format="ascii.csv", overwrite=True)
    except ExportError:
        raise
    except Exception as exc:
        raise ExportError(f"Could not write {fmt} file {p}: {exc}") from exc
    return p


def render_reproduce_script(provenance: ProvenanceRecord) -> str:
    """Return a standalone ``reproduce.py`` that re-runs the recorded query."""
    target = provenance.target
    params = provenance.query_parameters
    result = provenance.result
    mag = params.get("mag_limit")
    return f'''"""Re-run a SkyQuery VO catalogue query recorded on {provenance.timestamp_utc}.

Query id : {provenance.query_id}
Target   : {target.get("name") or "coordinates"}
Position : ICRS RA={target["ra_deg"]:.8f} deg, Dec={target["dec_deg"]:.8f} deg
Service  : {provenance.service["url"]}  table {provenance.catalogue["table"]}

The query is re-run at the *recorded resolved coordinates*, not by name, because
name resolvers may return slightly different positions over time.

Requirements:  pip install skyquery-vo   (version used: {provenance.software.get("skyquery-vo")})
Usage:         python reproduce.py
This script contacts a remote service; results can differ if the service or its
data have changed. The comparison at the end reports any difference.
"""

import astropy.units as u
from astropy.coordinates import SkyCoord

from skyquery_vo import SkyQuery

RECORDED_ROW_COUNT = {result["row_count"]}
RECORDED_ID_SHA256 = {result.get("identifier_sha256")!r}
RECORDED_STATUS = {provenance.validation.get("status")!r}

client = SkyQuery()
target = client.resolve_target(
    SkyCoord({target["ra_deg"]!r} * u.deg, {target["dec_deg"]!r} * u.deg, frame="icrs")
)
results = client.cone_search(
    target=target,
    radius={params["radius_deg"]!r} * u.deg,
    catalogue={provenance.catalogue["id"]!r},
    limit={params["limit"]!r},
    mag_limit={mag!r},
    order_by_distance={params.get("order_by_distance", True)!r},
)

print(results.summary())
print()
same_count = len(results.table) == RECORDED_ROW_COUNT
same_ids = results.provenance.result.get("identifier_sha256") == RECORDED_ID_SHA256
print(f"Row count     : {{len(results.table)}} (recorded {{RECORDED_ROW_COUNT}})"
      f" -> {{'same' if same_count else 'DIFFERENT'}}")
print(f"Source IDs    : {{'identical' if same_ids else 'DIFFERENT'}}")
print(f"Status        : {{results.validation_report.status.value}} (recorded {{RECORDED_STATUS}})")
results.export("reproduced.vot", format="votable")
print("Wrote reproduced.vot")
'''


def _readme(provenance: ProvenanceRecord, files: list[str], units: dict[str, str | None]) -> str:
    target = provenance.target
    unit_lines = "\n".join(f"  {name:<20} {unit or '-'}" for name, unit in units.items())
    return f"""SkyQuery VO reproducibility bundle
==================================

Query id     : {provenance.query_id}
Created (UTC): {provenance.timestamp_utc}
Target       : {target.get("name") or "coordinates"}
Position     : RA={target["ra_deg"]:.8f} deg, Dec={target["dec_deg"]:.8f} deg (ICRS)
Radius       : {provenance.search_radius["value"]} {provenance.search_radius["unit"]}
Catalogue    : {provenance.catalogue["title"]} ({provenance.catalogue["data_release"]})
Service      : {provenance.service["url"]}
Rows         : {provenance.result["row_count"]}
Validation   : {provenance.validation["status"]} -- {provenance.validation.get("description", "")}

Files
-----
results.vot             VOTable 1.x; keeps units, UCDs, descriptions and null values.
                        Open in TOPCAT (File > Load Table) or Aladin.
results.fits            FITS binary table; keeps units (TUNITn). No UCDs. Column descriptions
                        survive only as astropy YAML COMMENT cards (other readers ignore them).
results.csv             Plain CSV; NO units or metadata (see column units below).
                        Empty cells are missing values.
query.adql              The exact ADQL sent to the service.
provenance.json         Machine-readable provenance record.
validation_report.json  Completeness and data-quality report.
reproduce.py            Re-runs the query with the skyquery_vo Python package.
SHA256SUMS              Checksums of the files above (sha256sum -c SHA256SUMS).

Column units (for the CSV file)
-------------------------------
{unit_lines}

Citation
--------
{chr(10).join("- " + c for c in provenance.citations)}

{provenance.acknowledgement}

Limitations
-----------
Remote services and datasets may change. Re-running reproduce.py checks whether the
same sources are returned. Completeness refers to the query as defined (cone, row
limit, filters), not to the completeness of the catalogue.

Bundle contents: {", ".join(files)}
"""


def write_bundle(
    table: Table,
    provenance: ProvenanceRecord,
    validation: Mapping[str, Any],
    path: str | Path,
    *,
    adql: str | None = None,
) -> Path:
    """Write a reproducibility bundle as a ``.zip`` file or a directory.

    Parameters
    ----------
    table : astropy.table.Table
        Result table.
    provenance : ProvenanceRecord
        Provenance of the query.
    validation : mapping
        ``ValidationReport.to_dict()`` output.
    path : str or Path
        Destination.  A path ending in ``.zip`` produces a zip archive,
        anything else a directory.
    adql : str, optional
        ADQL text; defaults to ``provenance.adql``.

    Returns
    -------
    Path
        The written archive or directory.
    """
    dest = Path(path)
    as_zip = dest.suffix.lower() == ".zip"
    workdir = Path(tempfile.mkdtemp(prefix="skyquery-bundle-")) if as_zip else dest
    workdir.mkdir(parents=True, exist_ok=True)
    try:
        infos = {
            "skyquery_query_id": provenance.query_id,
            "skyquery_service": provenance.service["url"],
            "skyquery_validation_status": str(validation.get("status")),
            "citation": "; ".join(provenance.citations),
        }
        coosys = None
        if {"ra", "dec"} <= set(table.colnames):
            coosys = ("ICRS", provenance.catalogue.get("epoch"), ("ra", "dec"))
        export_table(table, workdir / "results.vot", format="votable", infos=infos, coosys=coosys)
        export_table(table, workdir / "results.fits", format="fits")
        export_table(table, workdir / "results.csv", format="csv")
        (workdir / "query.adql").write_text((adql or provenance.adql) + "\n", encoding="utf-8", newline="\n")
        provenance.save(workdir / "provenance.json")
        (workdir / "validation_report.json").write_text(
            json.dumps(dict(validation), indent=2, default=str) + "\n", encoding="utf-8", newline="\n"
        )
        (workdir / "reproduce.py").write_text(
            render_reproduce_script(provenance), encoding="utf-8", newline="\n"
        )
        files = [
            "results.vot",
            "results.fits",
            "results.csv",
            "query.adql",
            "provenance.json",
            "validation_report.json",
            "reproduce.py",
        ]
        units = {c: (str(table[c].unit) if table[c].unit is not None else None) for c in table.colnames}
        (workdir / "README.txt").write_text(
            _readme(provenance, [*files, "README.txt"], units), encoding="utf-8", newline="\n"
        )
        files.append("README.txt")
        sums = "".join(f"{sha256_file(workdir / f)}  {f}\n" for f in files)
        (workdir / "SHA256SUMS").write_text(sums, encoding="utf-8", newline="\n")
        files.append("SHA256SUMS")

        if as_zip:
            dest.parent.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(dest, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                for f in files:
                    zf.write(workdir / f, arcname=f)
        return dest
    except ExportError:
        raise
    except Exception as exc:
        raise ExportError(f"Could not write bundle {dest}: {exc}") from exc
    finally:
        if as_zip:
            shutil.rmtree(workdir, ignore_errors=True)
