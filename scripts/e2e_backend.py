"""SYNTHETIC test backend for the Playwright end-to-end suite.

Runs the real FastAPI app and the real SkyQuery/PyVO code path, but the TAP
service is replaced at the HTTP transport level by the fake server from
``tests/synthetic.py`` and name resolution uses a fixed table.  All returned
"sources" are random synthetic values.  Never use this for science.

    python scripts/e2e_backend.py --port 8001
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT))

import astropy.units as u  # noqa: E402
import uvicorn  # noqa: E402
from astropy.coordinates import SkyCoord  # noqa: E402
from synthetic import FAKE_URL, FakeAdapter, FakeTAP, synthetic_table, votable_bytes  # noqa: E402

import skyquery_vo.coordinates as coords  # noqa: E402
from api.config import Settings  # noqa: E402
from api.main import create_app  # noqa: E402
from skyquery_vo import CATALOGUES, SkyQuery  # noqa: E402
from skyquery_vo._http import TimeoutSession  # noqa: E402

KNOWN = {"pleiades": (56.75, 24.1167), "m31": (10.6847, 41.2690), "vega": (279.2347, 38.7837)}


def fake_from_name(name: str, frame: str = "icrs") -> SkyCoord:
    ra, dec = KNOWN.get(name.lower(), (56.75, 24.1167))
    return SkyCoord(ra * u.deg, dec * u.deg, frame="icrs")


def build_app():  # type: ignore[no-untyped-def]
    for key in list(CATALOGUES):
        CATALOGUES.pop(key)
    from skyquery_vo.registry import _GAIA_ACK, _gaia_columns

    CATALOGUES["gaia_dr3"] = replace(
        __import__("skyquery_vo.registry", fromlist=["x"]).CatalogueSpec(
            id="gaia_dr3",
            title="SYNTHETIC test catalogue (e2e only)",
            data_release="synthetic",
            service_url=FAKE_URL,
            table="gaiadr3.gaia_source",
            id_column="source_id",
            ra_column="ra",
            dec_column="dec",
            columns=_gaia_columns(),
            citation="SYNTHETIC - no citation",
            acknowledgement=_GAIA_ACK,
            reference_url="https://example.org",
            provider="test",
            notes="SYNTHETIC data for automated tests.",
            schema_verified=True,
        )
    )
    coords.SkyCoord.from_name = staticmethod(fake_from_name)  # type: ignore[method-assign]
    server = FakeTAP()

    def responder(params: dict[str, str]) -> tuple[int, bytes]:
        maxrec = int(params.get("MAXREC", "101"))
        n = min(maxrec, 60)
        return 200, votable_bytes(synthetic_table(n, missing_parallax=5))

    server.responder = responder
    session = TimeoutSession(10)
    session.mount("https://fake-tap.example.org", FakeAdapter(server))
    client = SkyQuery(session=session)
    settings = replace(Settings(), rate_limit_per_minute=1000, cors_origins=["*"])
    return create_app(settings, client)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8001)
    args = ap.parse_args()
    uvicorn.run(build_app(), host="127.0.0.1", port=args.port, log_level="warning")
