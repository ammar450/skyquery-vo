"""Small, reproducible technical evaluation of SkyQuery VO.

Three experiments, written to benchmarks/results/:

E1  live_radius.json      Wall-clock time and row counts of bounded Gaia DR3 cone
                          searches (ESA Gaia Archive) for increasing radii.  LIVE.
E2  validation.json       Can the validator tell complete, truncated, user-limited,
                          unknown and failed results apart, compared with a naive
                          "fewer rows than the limit means complete" rule?  SYNTHETIC.
E3  export_formats.json   File size, write/read time and metadata preserved by
                          VOTable, FITS, ECSV and CSV for one live result.  LIVE data,
                          local measurement.
E4  cross_service.json    The same cone on the ESA archive and on GAVO: identical
                          sources? identical values?  LIVE.

Usage:
    python benchmarks/run_benchmarks.py            # all experiments
    python benchmarks/run_benchmarks.py --offline  # E2 only (no network)

Responsible use: E1 sends at most 2 x 5 small queries (<= 8 arcmin, <= 5000 rows)
with a pause between requests. Do not increase these limits casually; the ESA
archive is shared public infrastructure.
"""

from __future__ import annotations

import argparse
import io
import json
import platform
import statistics
import sys
import tempfile
import time
import warnings
from datetime import UTC, datetime
from pathlib import Path

import astropy.units as u
import numpy as np
from astropy.io.votable import parse
from astropy.table import Table

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))

from skyquery_vo import SkyQuery, __version__  # noqa: E402
from skyquery_vo.exceptions import ServiceError  # noqa: E402
from skyquery_vo.export import export_table  # noqa: E402
from skyquery_vo.provenance import software_versions  # noqa: E402
from skyquery_vo.queries import build_cone_query  # noqa: E402
from skyquery_vo.registry import get_catalogue  # noqa: E402
from skyquery_vo.validation import CompletenessStatus, failed_report, validate_result  # noqa: E402

OUT = ROOT / "benchmarks" / "results"
PLEIADES = (56.75, 24.1167)


def environment() -> dict[str, object]:
    return {
        "recorded_utc": datetime.now(UTC).isoformat(),
        "software": software_versions(),
        "machine": platform.machine(),
        "processor": platform.processor(),
        "python_implementation": platform.python_implementation(),
        "note": "Client-side wall-clock timings over the public internet from a single client network "
        "connection; they include network latency, queueing and transfer, not only server time.",
    }


# --------------------------------------------------------------------------- E1


def e1_live_radius(repeats: int = 2, pause: float = 3.0) -> dict[str, object]:
    client = SkyQuery(timeout=120, retries=0, cache_size=0, fetch_limits=False)
    radii = [1, 2, 4, 6, 8]  # arcmin
    runs = []
    for rep in range(repeats):
        for r in radii:
            entry: dict[str, object] = {"radius_arcmin": r, "repeat": rep}
            try:
                res = client.cone_search(PLEIADES, r * u.arcmin, "gaia_dr3", limit=5000, use_cache=False)
                t = res.table
                entry.update(
                    status=res.status,
                    rows=len(t),
                    wall_clock_s=res.provenance.execution["wall_clock_seconds"],
                    request_s=res.provenance.execution["request_seconds"],
                    missing_parallax=int(res.validation_report.missing_values.get("parallax", 0)),
                    missing_bp=int(res.validation_report.missing_values.get("phot_bp_mean_mag", 0)),
                    query_status=res.validation_report.query_status,
                )
            except ServiceError as exc:
                entry.update(status="failed", error=f"{type(exc).__name__}: {exc}"[:300])
            runs.append(entry)
            print("E1", entry)
            time.sleep(pause)
    summary = []
    for r in radii:
        ok = [x for x in runs if x["radius_arcmin"] == r and x["status"] != "failed"]
        times = [float(x["wall_clock_s"]) for x in ok]  # type: ignore[arg-type]
        summary.append(
            {
                "radius_arcmin": r,
                "successful_runs": len(ok),
                "rows": ok[0]["rows"] if ok else None,
                "median_wall_clock_s": round(statistics.median(times), 3) if times else None,
                "min_wall_clock_s": round(min(times), 3) if times else None,
                "max_wall_clock_s": round(max(times), 3) if times else None,
                "failures": sum(1 for x in runs if x["radius_arcmin"] == r and x["status"] == "failed"),
            }
        )
    return {
        "experiment": "E1 live cone-search timing vs radius",
        "service": get_catalogue("gaia_dr3").service_url,
        "table": get_catalogue("gaia_dr3").table,
        "centre_icrs_deg": PLEIADES,
        "row_limit": 5000,
        "repeats": repeats,
        "runs": runs,
        "summary": summary,
    }


# --------------------------------------------------------------------------- E2


def e2_validation(cases_per_class: int = 50, seed: int = 1) -> dict[str, object]:
    """Classify synthetic responses with known ground truth."""
    from synthetic import synthetic_table, votable_bytes

    spec = get_catalogue("gaia_dr3")
    rng = np.random.default_rng(seed)
    limit = 100
    query = build_cone_query(spec, PLEIADES[0], PLEIADES[1], 0.1, limit=limit)
    truth_counts: dict[str, int] = {}
    correct = 0
    naive_correct = 0
    confusion: dict[str, dict[str, int]] = {}
    total = 0

    def naive(n_rows: int, failed: bool) -> str:
        # the rule many scripts implicitly use: HTTP OK and fewer rows than asked => complete
        if failed:
            return "failed"
        if n_rows == 0:
            return "empty"
        return "complete" if n_rows < limit else "user_limited"

    for cls in ["complete", "truncated", "user_limited", "empty", "unknown", "failed"]:
        for _ in range(cases_per_class):
            n = int(rng.integers(1, limit))  # strictly below the user limit
            failed = False
            if cls == "complete":
                xml = votable_bytes(synthetic_table(n, seed=int(rng.integers(1e6))), status="OK")
            elif cls == "truncated":
                pos = str(rng.choice(["before", "after", "root"]))
                tbl = synthetic_table(n, seed=int(rng.integers(1e6)))
                xml = (
                    votable_bytes(tbl, status="OK", trailing_status="OVERFLOW")
                    if pos == "after"
                    else votable_bytes(tbl, status="OVERFLOW", position=pos)
                )
            elif cls == "user_limited":
                n = limit + 1  # probe row present
                xml = votable_bytes(synthetic_table(n, seed=int(rng.integers(1e6))), status="OK")
            elif cls == "empty":
                n = 0
                xml = votable_bytes(synthetic_table(0), status="OK")
            elif cls == "unknown":
                xml = votable_bytes(synthetic_table(n, seed=int(rng.integers(1e6))), status=None)
            else:
                failed = True
                n = 0
                xml = votable_bytes(synthetic_table(0), status="ERROR")
            vot = parse(io.BytesIO(xml))
            table = vot.get_first_table().to_table(use_names_over_ids=True)
            if failed:
                predicted = failed_report("QUERY_STATUS=ERROR", query=query).status.value
            else:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    _, rep = validate_result(table, query=query, spec=spec, votable=vot)
                predicted = rep.completeness.value
            nv = naive(min(n, limit) if cls != "user_limited" else limit, failed)
            confusion.setdefault(cls, {}).setdefault(predicted, 0)
            confusion[cls][predicted] += 1
            correct += predicted == cls
            naive_correct += nv == cls
            truth_counts[cls] = truth_counts.get(cls, 0) + 1
            total += 1

    return {
        "experiment": "E2 completeness classification on SYNTHETIC responses",
        "synthetic": True,
        "cases": total,
        "cases_per_class": truth_counts,
        "row_limit": limit,
        "validator_accuracy": round(correct / total, 4),
        "naive_row_count_accuracy": round(naive_correct / total, 4),
        "validator_confusion": confusion,
        "note": "Ground truth is defined by construction. 'unknown' = response without "
        "QUERY_STATUS; the naive rule calls these complete. Failed responses are classified "
        "by the client's error path (PyVO raises DALQueryError on QUERY_STATUS=ERROR).",
        "statuses": [s.value for s in CompletenessStatus],
    }


# --------------------------------------------------------------------------- E3


def e3_export_formats(repeats: int = 5) -> dict[str, object]:
    client = SkyQuery(timeout=120, retries=1, fetch_limits=False)
    res = client.cone_search(PLEIADES, 6 * u.arcmin, "gaia_dr3", limit=2000)
    table = res.table
    out = []
    with tempfile.TemporaryDirectory() as d:
        for fmt, ext, reader in [
            ("votable", "vot", lambda p: parse(str(p)).get_first_table().to_table(use_names_over_ids=True)),
            ("fits", "fits", lambda p: Table.read(p)),
            ("ecsv", "ecsv", lambda p: Table.read(p, format="ascii.ecsv")),
            ("csv", "csv", lambda p: Table.read(p, format="ascii.csv")),
        ]:
            path = Path(d) / f"r.{ext}"
            w, r = [], []
            back = None
            for _ in range(repeats):
                t0 = time.perf_counter()
                export_table(table, path, format=fmt)
                w.append(time.perf_counter() - t0)
                t0 = time.perf_counter()
                back = reader(path)
                r.append(time.perf_counter() - t0)
            assert back is not None
            cols = table.colnames
            units_kept = sum(
                1
                for c in cols
                if table[c].unit is not None and c in back.colnames and back[c].unit == table[c].unit
            )
            units_total = sum(1 for c in cols if table[c].unit is not None)
            ucd_kept = sum(
                1
                for c in cols
                if table[c].meta.get("ucd") and back[c].meta.get("ucd") == table[c].meta.get("ucd")
            )
            ucd_total = sum(1 for c in cols if table[c].meta.get("ucd"))

            def norm(text: object) -> str:
                return " ".join(str(text).split())  # writers may re-wrap long descriptions

            desc_kept = sum(
                1
                for c in cols
                if table[c].description and norm(back[c].description) == norm(table[c].description)
            )
            desc_total = sum(1 for c in cols if table[c].description)
            null_src = int(np.sum(np.ma.getmaskarray(table["parallax"])))
            plx = back["parallax"]
            null_back = int(np.sum(np.ma.getmaskarray(plx) | np.isnan(np.ma.filled(plx.astype(float), 0.0))))
            ids_exact = bool(
                np.array_equal(np.asarray(back["source_id"]).astype(np.int64), np.asarray(table["source_id"]))
            )
            out.append(
                {
                    "format": fmt,
                    "bytes": path.stat().st_size,
                    "median_write_ms": round(1000 * statistics.median(w), 2),
                    "median_read_ms": round(1000 * statistics.median(r), 2),
                    "units_preserved": f"{units_kept}/{units_total}",
                    "ucds_preserved": f"{ucd_kept}/{ucd_total}",
                    "descriptions_preserved": f"{desc_kept}/{desc_total}",
                    "parallax_nulls_preserved": f"{null_back}/{null_src}",
                    "source_id_exact": ids_exact,
                }
            )
            print("E3", out[-1])
    return {
        "experiment": "E3 export format comparison",
        "dataset": f"Live Gaia DR3 cone, Pleiades, r=6 arcmin, {len(table)} rows, "
        f"{len(table.colnames)} columns",
        "query_id": res.provenance.query_id,
        "repeats": repeats,
        "results": out,
    }


# --------------------------------------------------------------------------- E4


def e4_cross_service() -> dict[str, object]:
    client = SkyQuery(timeout=120, retries=1, cache_size=0)
    out: dict[str, object] = {
        "experiment": "E4 cross-service consistency (same ADQL cone on two Gaia DR3 TAP services)",
        "centre_icrs_deg": list(PLEIADES),
        "radius_deg": 0.1,
        "row_limit": 2000,
    }
    runs, tables = [], {}
    for cat in ["gaia_dr3", "gaia_dr3_gavo"]:
        r = client.cone_search(PLEIADES, 0.1 * u.deg, cat, limit=2000, use_cache=False)
        tables[cat] = r.table
        runs.append(
            {
                "catalogue": cat,
                "service": r.provenance.service["url"],
                "table": r.catalogue.table,
                "rows": len(r),
                "status": r.status,
                "query_status": r.validation_report.query_status,
                "wall_clock_s": r.provenance.execution["wall_clock_seconds"],
                "identifier_sha256": r.provenance.result["identifier_sha256"],
                "missing_values": {k: int(v) for k, v in r.validation_report.missing_values.items()},
            }
        )
        time.sleep(2)
    a, b = tables["gaia_dr3"], tables["gaia_dr3_gavo"]
    ia = {int(s): i for i, s in enumerate(np.asarray(a["source_id"]))}
    ib = {int(s): i for i, s in enumerate(np.asarray(b["source_id"]))}
    common = sorted(set(ia) & set(ib))
    columns = {}
    for col in ["ra", "dec", "parallax", "pmra", "phot_g_mean_mag", "phot_bp_mean_mag", "ruwe"]:
        x = np.ma.filled(np.ma.asarray(a[col][[ia[s] for s in common]]).astype(float), np.nan)
        y = np.ma.filled(np.ma.asarray(b[col][[ib[s] for s in common]]).astype(float), np.nan)
        both = ~np.isnan(x) & ~np.isnan(y)
        columns[col] = {
            "compared": int(both.sum()),
            "max_abs_diff": float(np.max(np.abs(x[both] - y[both]))) if both.any() else None,
            "null_pattern_identical": bool(np.array_equal(np.isnan(x), np.isnan(y))),
        }
    out["runs"] = runs
    out["comparison"] = {
        "common_ids": len(common),
        "only_in_esa": len(set(ia) - set(ib)),
        "only_in_gavo": len(set(ib) - set(ia)),
        "identifier_checksums_equal": runs[0]["identifier_sha256"] == runs[1]["identifier_sha256"],
        "columns": columns,
    }
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true", help="run only the synthetic experiment E2")
    ap.add_argument(
        "--only",
        choices=["live_radius", "validation", "export_formats", "cross_service"],
        help="run one experiment",
    )
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    env = environment()
    all_exps = [
        ("live_radius", e1_live_radius),
        ("validation", e2_validation),
        ("export_formats", e3_export_formats),
        ("cross_service", e4_cross_service),
    ]
    exps = [e for e in all_exps if e[0] == "validation"] if args.offline else all_exps
    if args.only:
        exps = [e for e in all_exps if e[0] == args.only]
    for name, fn in exps:
        try:
            data = fn()
        except ServiceError as exc:
            data = {"experiment": name, "failed": True, "error": str(exc)[:500]}
            print(f"{name} FAILED: {exc}")
        data["environment"] = env
        data["skyquery_version"] = __version__
        (OUT / f"{name}.json").write_text(
            json.dumps(data, indent=2, default=str) + "\n", encoding="utf-8", newline="\n"
        )
        print("wrote", OUT / f"{name}.json")


if __name__ == "__main__":
    main()
