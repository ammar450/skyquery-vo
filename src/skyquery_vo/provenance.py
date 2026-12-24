"""Machine-readable provenance records for catalogue queries.

A provenance record captures *what was asked, of whom, when, with which
software, and what came back*, so that a query can be re-run and its
result compared.  It is a plain JSON document; the field names are stable
and documented in ``docs/architecture/provenance-schema.md``.

Re-running a query does not guarantee identical rows: services can change
software, limits and even data (e.g. re-processing).  The record therefore
stores the row count, a checksum of the returned identifiers, and the
validation outcome, so differences can be detected rather than assumed away.
"""

from __future__ import annotations

import hashlib
import json
import platform
import sys
import uuid
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from importlib import metadata
from pathlib import Path
from typing import Any

import numpy as np
from astropy.table import Table

from ._version import __version__

__all__ = [
    "PROVENANCE_SCHEMA_VERSION",
    "ProvenanceRecord",
    "identifier_checksum",
    "sha256_file",
    "software_versions",
]

PROVENANCE_SCHEMA_VERSION = "1.0"


def software_versions() -> dict[str, str]:
    """Versions of SkyQuery VO, Python and the key scientific dependencies."""
    versions = {"skyquery-vo": __version__, "python": platform.python_version()}
    for pkg in ("pyvo", "astropy", "numpy", "requests"):
        try:
            versions[pkg] = metadata.version(pkg)
        except metadata.PackageNotFoundError:
            versions[pkg] = "not installed"
    versions["platform"] = f"{platform.system()} {platform.release()} ({platform.machine()})"
    return versions


def identifier_checksum(table: Table, column: str) -> str | None:
    """SHA-256 of the sorted identifiers in ``column``.

    This fingerprints *which* sources were returned independently of row
    order and of the serialisation format, so two runs can be compared.
    """
    if column not in table.colnames or len(table) == 0:
        return None
    ids = np.sort(np.ma.compressed(np.ma.asarray(table[column])).astype(str))
    return hashlib.sha256("\n".join(ids.tolist()).encode()).hexdigest()


def sha256_file(path: str | Path) -> str:
    """Return the hex SHA-256 digest of a file."""
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


@dataclass
class ProvenanceRecord:
    """Provenance of a single catalogue query.

    See ``docs/architecture/provenance-schema.md`` for the field meanings.
    """

    query_id: str
    timestamp_utc: str
    target: dict[str, Any]
    search_radius: dict[str, Any]
    catalogue: dict[str, Any]
    service: dict[str, Any]
    adql: str
    query_parameters: dict[str, Any]
    execution: dict[str, Any]
    result: dict[str, Any]
    validation: dict[str, Any]
    software: dict[str, str] = field(default_factory=software_versions)
    citations: list[str] = field(default_factory=list)
    acknowledgement: str = ""
    notes: list[str] = field(default_factory=list)
    schema_version: str = PROVENANCE_SCHEMA_VERSION

    @staticmethod
    def new_id() -> str:
        """A random, globally unique query identifier."""
        return str(uuid.uuid4())

    @staticmethod
    def now() -> str:
        return datetime.now(UTC).isoformat()

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def to_json(self, *, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent, sort_keys=False, default=str)

    def save(self, path: str | Path) -> Path:
        """Write the record as UTF-8 JSON and return the path."""
        p = Path(path)
        p.write_text(self.to_json() + "\n", encoding="utf-8", newline="\n")
        return p

    @classmethod
    def load(cls, path: str | Path) -> ProvenanceRecord:
        """Read a record written by :meth:`save`."""
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        known = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in data.items() if k in known})


def default_notes() -> list[str]:
    return [
        "Remote services and datasets can change: re-running this query later may return "
        "different rows. Compare result.row_count and result.identifier_sha256.",
        "Completeness refers to the query as defined (cone, row limit, filters), not to the "
        "completeness of the catalogue itself.",
        f"Recorded by SkyQuery VO {__version__} on Python {sys.version.split()[0]}.",
    ]
