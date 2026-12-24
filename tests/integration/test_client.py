"""SkyQuery client against a fake TAP server, exercising PyVO's real HTTP and parsing code."""

import astropy.units as u
import pytest
from synthetic import CENTRE, synthetic_table, votable_bytes

from skyquery_vo import CompletenessStatus, SkyQuery
from skyquery_vo.exceptions import (
    InvalidInputError,
    MalformedResponseError,
    QueryExecutionError,
    ServiceError,
    ServiceTimeoutError,
)


def _sync_params(server):
    return [p for m, path, p in server.requests_seen if path.endswith("/sync")]


def test_sync_cone_search(client, fake_server):
    res = client.cone_search(CENTRE, 0.1 * u.deg, "fake_gaia", limit=100)
    assert len(res) == 10
    assert res.validation_report.status is CompletenessStatus.COMPLETE
    sent = _sync_params(fake_server)[-1]
    assert sent["MAXREC"] == "101" and sent["LANG"] == "ADQL" and sent["REQUEST"] == "doQuery"
    assert sent["QUERY"] == res.adql
    assert res.table["ang_sep"].unit == u.deg
    assert res.table.meta["skyquery_query_id"] == res.provenance.query_id


def test_service_limits_read_from_capabilities(client):
    limits = client.service_limits("fake_gaia")
    assert limits.hardlimit == 16_000_000 and limits.maxrec_default == 2000
    assert limits.async_execution_duration == 3600
    assert any(lang.startswith("ADQL") for lang in limits.languages)


def test_truncated_by_service(client, fake_server):
    fake_server.responder = lambda p: (
        200,
        votable_bytes(synthetic_table(30), status="OK", trailing_status="OVERFLOW"),
    )
    res = client.cone_search(CENTRE, 0.1, "fake_gaia", limit=100)
    assert res.validation_report.status is CompletenessStatus.TRUNCATED
    assert res.provenance.validation["status"] == "truncated"


def test_user_limited_via_probe_row(client, fake_server):
    fake_server.responder = lambda p: (200, votable_bytes(synthetic_table(int(p["MAXREC"]))))
    res = client.cone_search(CENTRE, 0.1, "fake_gaia", limit=25)
    assert len(res) == 25 and res.status == "user_limited"


def test_hardlimit_reached_is_unknown(client, fake_server):
    fake_server.hardlimit = 40
    fake_server.responder = lambda p: (200, votable_bytes(synthetic_table(40)))
    res = client.cone_search(CENTRE, 0.1, "fake_gaia", limit=100)
    assert res.status == "unknown"


def test_empty_result(client, fake_server):
    fake_server.responder = lambda p: (200, votable_bytes(synthetic_table(0)))
    res = client.cone_search(CENTRE, 0.1, "fake_gaia", limit=100)
    assert res.status == "empty" and len(res) == 0


def test_query_error_is_raised(client, fake_server):
    fake_server.responder = lambda p: (200, votable_bytes(synthetic_table(0), status="ERROR"))
    with pytest.raises(QueryExecutionError):
        client.cone_search(CENTRE, 0.1, "fake_gaia", limit=10)


def test_malformed_response(client, fake_server):
    fake_server.responder = lambda p: (200, b"<html>definitely not a votable")
    with pytest.raises(MalformedResponseError):
        client.cone_search(CENTRE, 0.1, "fake_gaia", limit=10)


def test_transient_503_is_retried(client, fake_server):
    fake_server.fail_times = 2
    res = client.cone_search(CENTRE, 0.1, "fake_gaia", limit=10)
    assert len(res) == 10
    assert len(_sync_params(fake_server)) == 3


def test_retries_exhausted(client, fake_server):
    fake_server.fail_times = 10
    with pytest.raises(ServiceError) as exc:
        client.cone_search(CENTRE, 0.1, "fake_gaia", limit=10)
    assert exc.value.transient and exc.value.status_code == 503
    assert len(_sync_params(fake_server)) == 3  # 1 + 2 retries


def test_non_transient_http_error_not_retried(client, fake_server):
    fake_server.fail_times, fake_server.fail_status = 5, 400
    with pytest.raises(ServiceError) as exc:
        client.cone_search(CENTRE, 0.1, "fake_gaia", limit=10)
    assert not exc.value.transient
    assert len(_sync_params(fake_server)) == 1


def test_timeout(client, fake_server):
    fake_server.timeout_on = "/sync"
    with pytest.raises(ServiceTimeoutError):
        client.cone_search(CENTRE, 0.1, "fake_gaia", limit=10)


def test_capabilities_failure_does_not_block_query(client, fake_server):
    fake_server.timeout_on = "/capabilities"
    res = client.cone_search(CENTRE, 0.1, "fake_gaia", limit=100)
    assert res.status == "complete" and res.provenance.service["limits"] is None


def test_results_are_cached(client, fake_server):
    a = client.cone_search(CENTRE, 0.1, "fake_gaia", limit=50)
    b = client.cone_search(CENTRE, 0.1, "fake_gaia", limit=50)
    assert a is b and len(_sync_params(fake_server)) == 1
    client.cone_search(CENTRE, 0.1, "fake_gaia", limit=50, use_cache=False)
    assert len(_sync_params(fake_server)) == 2


def test_cache_is_bounded(fake_server, fake_spec):
    from synthetic import FakeAdapter

    from skyquery_vo._http import TimeoutSession

    s = TimeoutSession(5)
    s.mount("https://fake-tap.example.org", FakeAdapter(fake_server))
    c = SkyQuery(session=s, cache_size=2)
    for lim in (10, 11, 12):
        c.cone_search(CENTRE, 0.1, "fake_gaia", limit=lim)
    assert len(c._cache) == 2


def test_async_mode(client, fake_server):
    res = client.cone_search(CENTRE, 0.1, "fake_gaia", limit=100, mode="async")
    assert res.status == "complete" and res.provenance.execution["mode"] == "async"
    paths = [(m, p) for m, p, _ in fake_server.requests_seen]
    assert ("POST", "/tap/async") in paths and ("DELETE", "/tap/async/job1") in paths
    assert fake_server.last_async_params["MAXREC"] == "101"


def test_auto_mode_uses_async_for_large_limits(client, fake_server):
    client.async_row_threshold = 50
    res = client.cone_search(CENTRE, 0.1, "fake_gaia", limit=60)
    assert res.provenance.execution["mode"] == "async"


def test_async_job_error(client, fake_server):
    fake_server.job_phase, fake_server.job_error = "ERROR", "Query timed out on server"
    with pytest.raises(QueryExecutionError, match="ERROR"):
        client.cone_search(CENTRE, 0.1, "fake_gaia", limit=10, mode="async")


def test_submit_and_cancel(client, fake_server):
    fake_server.job_phase = "EXECUTING"
    handle = client.submit_cone_search(CENTRE, 0.1, "fake_gaia", limit=10)
    assert handle.job_url.endswith("/async/job1")
    assert handle.phase == "EXECUTING"
    handle.cancel()
    seen = [(m, p, q.get("PHASE")) for m, p, q in fake_server.requests_seen]
    assert ("POST", "/tap/async/job1/phase", "ABORT") in seen


def test_submit_and_fetch(client, fake_server):
    handle = client.submit_cone_search(CENTRE, 0.1, "fake_gaia", limit=100)
    res = handle.result()
    assert len(res) == 10 and res.provenance.execution["final_phase"] == "COMPLETED"


def test_bad_mode(client):
    with pytest.raises(InvalidInputError):
        client.cone_search(CENTRE, 0.1, "fake_gaia", mode="turbo")


def test_bad_timeout():
    with pytest.raises(InvalidInputError):
        SkyQuery(timeout=0)


def test_describe_and_verify_schema(client, fake_server):
    from astropy.table import Table

    rows = Table(
        rows=[
            ("source_id", "long", "", "meta.id", "id"),
            ("ra", "double", "deg", "pos.eq.ra", ""),
            ("dec", "double", "deg", "pos.eq.dec", ""),
            ("parallax", "double", "arcsec", "pos.parallax", ""),
        ],
        names=["column_name", "datatype", "unit", "ucd", "description"],
    )

    def responder(p):
        if "TAP_SCHEMA" in p["QUERY"]:
            assert "table_name = 'gaiadr3.gaia_source'" in p["QUERY"]
            return 200, votable_bytes(rows)
        return 200, votable_bytes(synthetic_table(1))

    fake_server.responder = responder
    report = client.verify_schema("fake_gaia")
    assert report["present"] == ["source_id", "ra", "dec", "parallax"]
    assert "phot_g_mean_mag" in report["missing"]
    assert report["unit_mismatches"] == [{"column": "parallax", "expected": "mas", "service": "arcsec"}]


def test_summary_text(client):
    res = client.cone_search(CENTRE, 0.1, "fake_gaia", limit=100)
    s = res.summary()
    assert "Rows       : 10" in s and "apparent" in s and "includes network" in s


def test_to_records_stringifies_ids(client, fake_server):
    fake_server.responder = lambda p: (200, votable_bytes(synthetic_table(5, missing_parallax=2)))
    res = client.cone_search(CENTRE, 0.1, "fake_gaia", limit=100)
    recs = res.to_records()
    assert recs[1]["source_id"] == str(65225812899613312 + 1024)
    assert recs[0]["parallax"] is None and isinstance(recs[3]["parallax"], float)


def test_build_query_returns_query_without_contacting_service(client, fake_server):
    q = client.build_query((56.75, 24.1167), 0.1, "fake_gaia", limit=100)
    assert q.adql.startswith("SELECT TOP 101") and q.limit == 100 and q.probe_limit == 101
    assert fake_server.requests_seen == []
