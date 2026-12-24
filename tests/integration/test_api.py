"""FastAPI endpoints against the fake TAP service."""

import io
import zipfile
from dataclasses import replace

import pytest
from astropy.io.votable import parse
from fastapi.testclient import TestClient
from synthetic import CENTRE, synthetic_table, votable_bytes

from api.config import Settings
from api.main import create_app


@pytest.fixture
def api(client):
    settings = replace(Settings(), rate_limit_per_minute=1000, max_rows=500)
    return TestClient(create_app(settings, client))


def _cone(api, **kw):
    body = {"ra": CENTRE[0], "dec": CENTRE[1], "radius_arcmin": 6, "catalogue": "fake_gaia", "limit": 100}
    body.update(kw)
    return api.post("/api/cone-search", json=body)


def test_health(api):
    r = api.get("/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"
    assert r.headers["x-content-type-options"] == "nosniff"


def test_catalogues_and_statuses(api):
    cats = api.get("/api/catalogues").json()
    assert cats[0]["id"] == "gaia_dr3" and cats[0]["citation"]
    assert "truncated" in api.get("/api/statuses").json()


def test_openapi(api):
    spec = api.get("/openapi.json").json()
    assert "/api/cone-search" in spec["paths"]


def test_cone_search(api):
    r = _cone(api)
    assert r.status_code == 200, r.text
    data = r.json()
    assert len(data["rows"]) == 10
    assert isinstance(data["rows"][0]["source_id"], str)
    assert int(data["rows"][1]["source_id"]) == 65225812899613312 + 1024  # no precision loss
    assert data["validation"]["status"] == "complete"
    assert data["adql"].startswith("SELECT TOP 101")
    cols = {c["name"]: c for c in data["columns"]}
    assert cols["parallax"]["unit"] == "mas" and cols["source_id"]["datatype"] == "string"
    assert data["provenance"]["query_id"] == data["query_id"]


def test_truncated_status_is_reported(api, fake_server):
    fake_server.responder = lambda p: (200, votable_bytes(synthetic_table(20), trailing_status="OVERFLOW"))
    assert _cone(api).json()["validation"]["status"] == "truncated"


def test_missing_values_become_null(api, fake_server):
    fake_server.responder = lambda p: (200, votable_bytes(synthetic_table(5, missing_parallax=2)))
    rows = _cone(api).json()["rows"]
    assert rows[0]["parallax"] is None and rows[4]["parallax"] is not None


@pytest.mark.parametrize(
    "override,fragment",
    [
        ({"ra": 400}, "ra"),
        ({"dec": -95}, "dec"),
        ({"radius_arcmin": 0}, "radius"),
        ({"radius_arcmin": 45}, "maximum"),
        ({"limit": 501}, "maximum"),
        ({"limit": 0}, "limit"),
        ({"catalogue": "../../etc"}, "catalogue"),
        ({"catalogue": "unknown_cat"}, "Unknown catalogue"),
        ({"ra": None, "dec": None}, "target"),
        ({"dec": None}, "together"),
        ({"adql": "SELECT * FROM x"}, "adql"),
        ({"service_url": "http://evil"}, "service_url"),
    ],
)
def test_input_validation(api, override, fragment):
    r = _cone(api, **override)
    assert r.status_code == 422, r.text
    assert fragment.lower() in r.json()["error"]["message"].lower()


def test_service_unavailable(api, fake_server):
    fake_server.fail_times = 99
    r = _cone(api)
    assert r.status_code == 503
    body = r.json()
    assert body["error"]["transient"] is True
    assert body["validation"]["status"] == "failed"


def test_service_timeout(api, fake_server):
    fake_server.timeout_on = "/sync"
    r = _cone(api)
    assert r.status_code == 504 and r.json()["error"]["type"] == "service_timeout"


def test_query_error_is_502(api, fake_server):
    fake_server.responder = lambda p: (200, votable_bytes(synthetic_table(0), status="ERROR"))
    assert _cone(api).status_code == 502


def test_resolve_coordinates(api):
    r = api.get("/api/resolve", params={"name": "56.75 24.1167"})
    assert r.status_code == 200 and r.json()["frame"] == "icrs"


def test_resolve_invalid_name(api):
    assert api.get("/api/resolve", params={"name": "<script>"}).status_code == 422


def test_export_and_bundle(api):
    qid = _cone(api).json()["query_id"]
    r = api.get(f"/api/results/{qid}/export", params={"format": "votable"})
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    vot = parse(io.BytesIO(r.content))
    assert len(vot.get_first_table().array) == 10
    r = api.get(f"/api/results/{qid}/export", params={"format": "csv"})
    assert r.text.splitlines()[0].startswith("source_id,ra,dec")
    r = api.get(f"/api/results/{qid}/bundle")
    assert r.status_code == 200
    names = zipfile.ZipFile(io.BytesIO(r.content)).namelist()
    assert "reproduce.py" in names and "provenance.json" in names


def test_export_errors(api):
    assert api.get("/api/results/not-an-id/export").status_code == 422
    missing = "00000000-0000-0000-0000-000000000000"
    assert api.get(f"/api/results/{missing}/bundle").status_code == 404
    qid = _cone(api).json()["query_id"]
    assert api.get(f"/api/results/{qid}/export", params={"format": "pickle"}).status_code == 422


def test_rate_limit(client):
    app = create_app(replace(Settings(), rate_limit_per_minute=2), client)
    api = TestClient(app)
    assert _cone(api).status_code == 200
    assert _cone(api).status_code == 200
    r = _cone(api)
    assert r.status_code == 429 and int(r.headers["retry-after"]) >= 1
    assert r.json()["error"]["type"] == "rate_limited"


def test_store_eviction():
    from api.services.store import RateLimiter, ResultStore

    class R:
        def __init__(self, i):
            self.provenance = type("P", (), {"query_id": f"q{i}"})()

    store = ResultStore(maxsize=2, ttl_seconds=60)
    for i in range(3):
        store.put(R(i))  # type: ignore[arg-type]
    assert store.get("q0") is None and store.get("q2") is not None and len(store) == 2
    expired = ResultStore(maxsize=2, ttl_seconds=-1)
    expired.put(R(9))  # type: ignore[arg-type]
    assert expired.get("q9") is None
    lim = RateLimiter(limit=1, window=60, max_keys=1)
    assert lim.check("a") is None and lim.check("a") is not None
    assert lim.check("b") is None and "a" not in lim._events
