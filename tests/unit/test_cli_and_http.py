import json

import pytest
import requests
from pyvo.dal.exceptions import DALFormatError, DALQueryError, DALRateLimitError, DALServiceError

from skyquery_vo import cli
from skyquery_vo._http import TimeoutSession, translate_exception, with_retries
from skyquery_vo.exceptions import (
    MalformedResponseError,
    QueryExecutionError,
    ServiceError,
    ServiceTimeoutError,
)


class TestTranslate:
    def test_timeout(self):
        assert isinstance(translate_exception(requests.Timeout("t")), ServiceTimeoutError)

    def test_connection(self):
        e = translate_exception(requests.ConnectionError("refused"))
        assert e.transient and not isinstance(e, ServiceTimeoutError)

    def test_rate_limit(self):
        e = translate_exception(DALRateLimitError("slow down", retry_after_seconds=7))
        assert e.status_code == 429 and e.transient and e.retry_after == 7

    def test_query_error(self):
        assert isinstance(translate_exception(DALQueryError("bad adql")), QueryExecutionError)

    def test_format_error(self):
        assert isinstance(translate_exception(DALFormatError(ValueError("x"))), MalformedResponseError)

    def test_service_error_codes(self):
        assert translate_exception(DALServiceError("x", code=503)).transient
        assert not translate_exception(DALServiceError("x", code=500)).transient

    def test_passthrough_and_unknown(self):
        e = ServiceError("x")
        assert translate_exception(e) is e
        assert "Unexpected" in str(translate_exception(KeyError("k")))


def test_with_retries_honours_retry_after():
    sleeps = []
    calls = iter(
        [DALRateLimitError("x", retry_after_seconds=3), DALRateLimitError("x", retry_after_seconds=3)]
    )

    def f():
        exc = next(calls, None)
        if exc:
            raise exc
        return "ok"

    assert with_retries(f, retries=3, sleep=sleeps.append) == "ok"
    assert len(sleeps) == 2 and all(2.3 < s < 3.7 for s in sleeps)


def test_with_retries_does_not_retry_query_errors():
    sleeps = []

    def f():
        raise DALQueryError("syntax")

    with pytest.raises(QueryExecutionError):
        with_retries(f, retries=3, sleep=sleeps.append)
    assert sleeps == []


def test_timeout_session_sets_default(monkeypatch):
    seen = {}

    def fake_request(self, method, url, *a, **kw):
        seen.update(kw)

    monkeypatch.setattr(requests.Session, "request", fake_request)
    s = TimeoutSession(12.5)
    s.get("https://example.org")
    assert seen["timeout"] == 12.5
    assert s.headers["User-Agent"].startswith("skyquery-vo/")


class TestCLI:
    def test_catalogues(self, capsys):
        assert cli.main(["catalogues"]) == 0
        assert "gaia_dr3" in capsys.readouterr().out

    def test_adql(self, capsys):
        assert cli.main(["adql", "56.75 24.1167", "--radius", "6arcmin", "--limit", "50"]) == 0
        out = capsys.readouterr().out
        assert out.startswith("SELECT TOP 51") and "0.1)" in out

    def test_invalid_input_exit_code(self, capsys):
        assert cli.main(["adql", "56.75 24.1167", "--radius", "5"]) == 2
        assert "exceeds" in capsys.readouterr().err

    def test_cone(self, client, capsys, monkeypatch, tmp_path):
        monkeypatch.setattr("skyquery_vo.client.SkyQuery", lambda **kw: client)
        out_vot = tmp_path / "o.vot"
        rc = cli.main(
            [
                "cone",
                "56.75 24.1167",
                "--radius",
                "0.1",
                "--catalogue",
                "fake_gaia",
                "--limit",
                "100",
                "--out",
                str(out_vot),
                "--provenance",
                str(tmp_path / "p.json"),
                "--bundle",
                str(tmp_path / "b.zip"),
            ]
        )
        assert rc == 0 and out_vot.exists() and (tmp_path / "b.zip").exists()
        assert "Validation status : complete" in capsys.readouterr().out

    def test_cone_json(self, client, capsys, monkeypatch):
        monkeypatch.setattr("skyquery_vo.client.SkyQuery", lambda **kw: client)
        assert cli.main(["cone", "56.75 24.1167", "--catalogue", "fake_gaia", "--json"]) == 0
        assert json.loads(capsys.readouterr().out)["status"] == "complete"

    def test_resolve_coordinates(self, capsys):
        assert cli.main(["resolve", "10.68 41.27"]) == 0
        assert json.loads(capsys.readouterr().out)["ra_deg"] == pytest.approx(10.68)
