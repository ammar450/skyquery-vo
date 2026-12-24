"""Small, bounded queries against real public VO services.

Opt-in only:  SKYQUERY_LIVE_TESTS=1 pytest tests/live -v

These tests contact external infrastructure.  They are kept deliberately
small (<= 0.05 deg cones, <= 200 rows) to avoid placing load on public
services.  A failure here may be an outage rather than a bug; the error
message says which.
"""

import astropy.units as u
import pytest

from skyquery_vo import SkyQuery
from skyquery_vo.exceptions import ServiceError, TargetResolutionError

pytestmark = pytest.mark.live

PLEIADES = (56.75, 24.1167)


@pytest.fixture(scope="module")
def live_client():
    return SkyQuery(timeout=90, retries=1)


def _run_or_report(fn):
    """Transient outages are reported as skips (clearly labelled); other errors fail."""
    try:
        return fn()
    except (ServiceError, TargetResolutionError) as exc:
        if getattr(exc, "transient", False):
            pytest.skip(f"REMOTE SERVICE UNAVAILABLE (not a SkyQuery result): {exc}")
        pytest.fail(f"Remote service error (not necessarily a SkyQuery bug): {exc}")


@pytest.mark.parametrize("catalogue", ["gaia_dr3", "gaia_dr3_gavo"])
def test_small_cone(live_client, catalogue):
    res = _run_or_report(lambda: live_client.cone_search(PLEIADES, 0.05 * u.deg, catalogue, limit=200))
    assert len(res) > 0
    assert res.validation_report.query_status in ("OK", "OVERFLOW")
    assert res.table["source_id"].dtype.kind == "i"


def test_user_limit_detected_live(live_client):
    res = _run_or_report(lambda: live_client.cone_search(PLEIADES, 0.05 * u.deg, "gaia_dr3", limit=10))
    assert res.status == "user_limited" and len(res) == 10


@pytest.mark.parametrize("catalogue", ["gaia_dr3", "gaia_dr3_gavo"])
def test_schema_matches_registry(live_client, catalogue):
    report = _run_or_report(lambda: live_client.verify_schema(catalogue))
    assert report["missing"] == [], report


def test_name_resolution(live_client):
    t = _run_or_report(lambda: live_client.resolve_target("Vega"))
    assert t.ra_deg == pytest.approx(279.2347, abs=0.01)
