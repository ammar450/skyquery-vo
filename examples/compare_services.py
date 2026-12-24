"""Run the same cone on the ESA Gaia Archive and the GAVO Data Center and compare.

    python examples/compare_services.py [RA DEC] [radius_arcmin]

Uses coordinates (no name resolver). Needs network access.
"""

import sys

import astropy.units as u

from skyquery_vo import SkyQuery

ra, dec = (float(sys.argv[1]), float(sys.argv[2])) if len(sys.argv) >= 3 else (56.75, 24.1167)
radius = float(sys.argv[3]) if len(sys.argv) >= 4 else 3.0

client = SkyQuery()
results = {
    cat: client.cone_search((ra, dec), radius * u.arcmin, cat, limit=2000)
    for cat in ("gaia_dr3", "gaia_dr3_gavo")
}
for cat, r in results.items():
    p = r.provenance
    print(
        f"{cat:14s} rows={len(r):5d} status={r.status:12s} "
        f"time={p.execution['wall_clock_seconds']:.1f}s ids={p.result['identifier_sha256']}"
    )
a, b = (r.provenance.result["identifier_sha256"] for r in results.values())
print("identical source sets:", a == b)
