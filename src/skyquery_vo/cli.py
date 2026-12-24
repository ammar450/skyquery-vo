"""Command-line interface: ``skyquery``.

Examples
--------
::

    skyquery catalogues
    skyquery resolve "Pleiades"
    skyquery adql Pleiades --radius 6arcmin --limit 500
    skyquery cone Pleiades --radius 0.1 --limit 2000 --out pleiades.vot
    skyquery cone "56.75 24.1167" --radius 6arcmin --bundle pleiades_bundle.zip
    skyquery inspect gaia_dr3
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from collections.abc import Sequence

from ._version import __version__
from .exceptions import SkyQueryError


def _common_query_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("target", help="Object name (e.g. 'Pleiades') or 'RA DEC' in degrees/sexagesimal")
    p.add_argument(
        "--radius", default="0.1", help="Cone radius; degrees or with unit, e.g. '6arcmin' (default 0.1)"
    )
    p.add_argument("--catalogue", default="gaia_dr3", help="Catalogue id (see 'skyquery catalogues')")
    p.add_argument("--limit", type=int, default=None, help="Maximum number of rows")
    p.add_argument("--mag-limit", type=float, default=None, help="Faint G-magnitude limit")
    p.add_argument("--no-order", action="store_true", help="Do not order by distance from centre")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="skyquery", description="SkyQuery VO command-line client")
    parser.add_argument("--version", action="version", version=f"skyquery-vo {__version__}")
    parser.add_argument("-v", "--verbose", action="store_true", help="Log progress to stderr")
    parser.add_argument("--timeout", type=float, default=60.0, help="HTTP timeout in seconds")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("catalogues", help="List curated catalogues")

    p = sub.add_parser("resolve", help="Resolve an object name to ICRS coordinates")
    p.add_argument("name")

    p = sub.add_parser("adql", help="Print the ADQL for a cone search without running it")
    _common_query_args(p)

    p = sub.add_parser("cone", help="Run a cone search and validate the result")
    _common_query_args(p)
    p.add_argument("--mode", choices=["auto", "sync", "async"], default="auto")
    p.add_argument("--out", help="Export table (.vot, .fits, .csv, .ecsv)")
    p.add_argument("--provenance", help="Write provenance JSON to this path")
    p.add_argument("--bundle", help="Write reproducibility bundle (.zip or directory)")
    p.add_argument("--json", action="store_true", help="Print the validation report as JSON")

    p = sub.add_parser("inspect", help="Show service limits and verify the catalogue schema")
    p.add_argument("catalogue")

    p = sub.add_parser("discover", help="Search the IVOA Registry for TAP services")
    p.add_argument("keyword")
    p.add_argument("--max", type=int, default=20)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    from .client import SkyQuery
    from .registry import list_catalogues

    client = SkyQuery(timeout=args.timeout)
    try:
        if args.command == "catalogues":
            for spec in list_catalogues():
                print(f"{spec.id:<14} {spec.title}\n{'':<14} {spec.service_url}  table {spec.table}")
        elif args.command == "resolve":
            print(json.dumps(client.resolve_target(args.name).to_dict(), indent=2))
        elif args.command == "adql":
            _, _, q = client.build_query(
                args.target,
                args.radius,
                args.catalogue,
                limit=args.limit,
                mag_limit=args.mag_limit,
                order_by_distance=not args.no_order,
            )
            print(q.adql)
        elif args.command == "cone":
            res = client.cone_search(
                args.target,
                args.radius,
                args.catalogue,
                limit=args.limit,
                mag_limit=args.mag_limit,
                order_by_distance=not args.no_order,
                mode=args.mode,
            )
            if args.json:
                print(json.dumps(res.validation_report.to_dict(), indent=2))
            else:
                print(res.summary())
                print()
                print(res.validation_report)
            if args.out:
                print(f"Wrote {res.export(args.out)}", file=sys.stderr)
            if args.provenance:
                print(f"Wrote {res.save_provenance(args.provenance)}", file=sys.stderr)
            if args.bundle:
                print(f"Wrote {res.save_bundle(args.bundle)}", file=sys.stderr)
            return 0 if res.validation_report.status.value != "failed" else 3
        elif args.command == "inspect":
            limits = client.service_limits(args.catalogue)
            print(
                json.dumps(
                    {
                        "limits": limits.to_dict() if limits else None,
                        "schema": client.verify_schema(args.catalogue),
                    },
                    indent=2,
                )
            )
        elif args.command == "discover":
            for s in client.discover_services(args.keyword, max_results=args.max):
                print(f"{s.title}\n  {s.ivoid}\n  {s.access_url}")
    except SkyQueryError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
