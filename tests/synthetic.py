"""SYNTHETIC test data generators.

Everything produced here is fabricated for automated tests and offline
demonstrations.  It imitates the *structure* of Gaia DR3 TAP responses but
the values are random and carry no astronomical meaning.  Every generated
VOTable carries ``<INFO name="SYNTHETIC" value="true">`` and a description
saying so.
"""

from __future__ import annotations

import io
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qs, urlparse

import numpy as np
import requests
from astropy.io.votable import from_table
from astropy.io.votable.tree import Info
from astropy.table import MaskedColumn, Table

CENTRE = (56.75, 24.1167)  # cone centre used by the fixtures (degrees)
#: Gaia-like identifiers above 2**53, to exercise 64-bit precision handling.
BASE_ID = 65225812899613312

_GAIA_UNITS = {
    "ra": "deg",
    "dec": "deg",
    "parallax": "mas",
    "parallax_error": "mas",
    "pmra": "mas / yr",
    "pmdec": "mas / yr",
    "phot_g_mean_mag": "mag",
    "phot_bp_mean_mag": "mag",
    "phot_rp_mean_mag": "mag",
    "ang_sep": None,
}
_UCDS = {
    "source_id": "meta.id",
    "ra": "pos.eq.ra;meta.main",
    "dec": "pos.eq.dec;meta.main",
    "parallax": "pos.parallax.trig",
    "phot_g_mean_mag": "phot.mag;em.opt",
}


def synthetic_table(
    n: int,
    *,
    seed: int = 42,
    radius_deg: float = 0.1,
    missing_parallax: int = 0,
    duplicate_ids: int = 0,
    drop_columns: Iterable[str] = (),
    unit_overrides: dict[str, str | None] | None = None,
    bad_coordinates: int = 0,
) -> Table:
    """A SYNTHETIC Gaia-like table of ``n`` rows inside a cone around :data:`CENTRE`."""
    rng = np.random.default_rng(seed)
    r = radius_deg * np.sqrt(rng.uniform(0, 1, n)) * 0.98
    theta = rng.uniform(0, 2 * np.pi, n)
    dec = CENTRE[1] + r * np.sin(theta)
    ra = CENTRE[0] + r * np.cos(theta) / np.cos(np.radians(CENTRE[1]))
    ids = BASE_ID + np.arange(n, dtype=np.int64) * 1024
    if duplicate_ids:
        ids[-duplicate_ids:] = ids[0]
    g = rng.uniform(8, 20.5, n)
    plx = MaskedColumn(rng.normal(7.3, 1.5, n), name="parallax")
    if missing_parallax:
        plx.mask = np.zeros(n, bool)
        plx.mask[:missing_parallax] = True
    t = Table()
    t["source_id"] = ids
    t["ra"] = ra
    t["dec"] = dec
    if bad_coordinates:
        t["dec"][:bad_coordinates] = 95.0
    t["parallax"] = plx
    t["parallax_error"] = rng.uniform(0.02, 0.5, n)
    t["pmra"] = rng.normal(19.9, 2.0, n)
    t["pmdec"] = rng.normal(-45.4, 2.0, n)
    t["phot_g_mean_mag"] = g
    t["phot_bp_mean_mag"] = g + rng.uniform(0.2, 1.2, n)
    t["phot_rp_mean_mag"] = g - rng.uniform(0.4, 1.0, n)
    t["ruwe"] = rng.uniform(0.8, 1.6, n)
    t["ang_sep"] = r
    for name, unit in {**_GAIA_UNITS, **(unit_overrides or {})}.items():
        if name in t.colnames:
            t[name].unit = unit
    for name, ucd in _UCDS.items():
        t[name].meta["ucd"] = ucd
    t["source_id"].description = "SYNTHETIC identifier (test fixture)"
    for col in drop_columns:
        t.remove_column(col)
    return t


def votable_bytes(
    table: Table,
    *,
    status: str | None = "OK",
    position: str = "before",
    trailing_status: str | None = None,
) -> bytes:
    """Serialise ``table`` as a TAP-style VOTable response.

    Parameters
    ----------
    status : str or None
        ``QUERY_STATUS`` value in the results RESOURCE (``None`` omits it).
    position : {"before", "after", "root"}
        Where the status INFO goes: before the TABLE, after the TABLE (as
        services that discover overflow while streaming do), or at the
        VOTABLE root.
    trailing_status : str, optional
        An additional status INFO written after the TABLE, e.g. ``"OVERFLOW"``
        following an initial ``"OK"`` (the ESA Gaia Archive layout).
    """
    vot = from_table(table)
    res = vot.resources[0]
    res.type = "results"
    res.infos.append(Info(name="SYNTHETIC", value="true"))
    vot.description = "SYNTHETIC TEST FIXTURE - not astronomical data"
    if status is not None and position == "before":
        res.infos.append(Info(name="QUERY_STATUS", value=status))
    buf = io.BytesIO()
    vot.to_xml(buf)
    xml = buf.getvalue().decode("utf-8")
    after = []
    if status is not None and position == "after":
        after.append(status)
    if trailing_status:
        after.append(trailing_status)
    if after:
        infos = "".join(f'<INFO name="QUERY_STATUS" value="{s}"/>\n' for s in after)
        xml = re.sub(r"(</TABLE>\s*)(</RESOURCE>)", lambda m: m.group(1) + infos + m.group(2), xml, count=1)
    if status is not None and position == "root":
        xml = re.sub(
            r"(<VOTABLE[^>]*>)",
            lambda m: m.group(1) + f'\n<INFO name="QUERY_STATUS" value="{status}"/>',
            xml,
            count=1,
        )
    return xml.encode("utf-8")


# --------------------------------------------------------------------------- #
# A fake TAP service at the HTTP level, so tests exercise PyVO's real parsing
# --------------------------------------------------------------------------- #

FAKE_URL = "https://fake-tap.example.org/tap"

CAPABILITIES = b"""<?xml version="1.0" encoding="UTF-8"?>
<vosi:capabilities xmlns:vosi="http://www.ivoa.net/xml/VOSICapabilities/v1.0"
  xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
  xmlns:vs="http://www.ivoa.net/xml/VODataService/v1.1"
  xmlns:tr="http://www.ivoa.net/xml/TAPRegExt/v1.0">
 <capability standardID="ivo://ivoa.net/std/TAP" xsi:type="tr:TableAccess">
  <interface xsi:type="vs:ParamHTTP" role="std"><accessURL use="base">https://fake-tap.example.org/tap</accessURL></interface>
  <language><name>ADQL</name><version ivo-id="ivo://ivoa.net/std/ADQL#v2.0">2.0</version>
   <description>ADQL 2.0</description></language>
  <outputFormat><mime>application/x-votable+xml</mime></outputFormat>
  <executionDuration><default>3600</default><hard>7200</hard></executionDuration>
  <outputLimit><default unit="row">2000</default><hard unit="row">%(hard)d</hard></outputLimit>
 </capability>
</vosi:capabilities>
"""


def uws_job(job_url: str, phase: str, *, error: str | None = None) -> bytes:
    results = (
        f'<uws:results><uws:result id="result" xlink:href="{job_url}/results/result"/></uws:results>'
        if phase == "COMPLETED"
        else "<uws:results/>"
    )
    err = (
        f'<uws:errorSummary type="fatal"><uws:message>{error}</uws:message></uws:errorSummary>'
        if error
        else ""
    )
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<uws:job xmlns:uws="http://www.ivoa.net/xml/UWS/v1.0" xmlns:xlink="http://www.w3.org/1999/xlink"
  xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" version="1.1">
 <uws:jobId>job1</uws:jobId>
 <uws:runId xsi:nil="true"/>
 <uws:ownerId xsi:nil="true"/>
 <uws:phase>{phase}</uws:phase>
 <uws:quote xsi:nil="true"/>
 <uws:creationTime>2026-01-01T00:00:00Z</uws:creationTime>
 <uws:startTime>2026-01-01T00:00:01Z</uws:startTime>
 <uws:endTime>2026-01-01T00:00:02Z</uws:endTime>
 <uws:executionDuration>3600</uws:executionDuration>
 <uws:destruction>2026-01-08T00:00:00Z</uws:destruction>
 <uws:parameters><uws:parameter id="lang">ADQL</uws:parameter></uws:parameters>
 {results}
 {err}
</uws:job>""".encode()


@dataclass
class FakeTAP:
    """Behaviour of the fake TAP server; tests mutate these fields."""

    responder: Callable[[dict[str, str]], tuple[int, bytes]] = lambda params: (200, b"")
    hardlimit: int = 16_000_000
    job_phase: str = "COMPLETED"
    job_error: str | None = None
    fail_times: int = 0
    fail_status: int = 503
    requests_seen: list[tuple[str, str, dict[str, str]]] = field(default_factory=list)
    timeout_on: str | None = None

    def handle(self, method: str, url: str, body: str | None) -> tuple[int, bytes, dict[str, str]]:
        parsed = urlparse(url)
        params = {k: v[0] for k, v in parse_qs(parsed.query).items()}
        if body:
            params.update({k: v[0] for k, v in parse_qs(body).items()})
        path = parsed.path
        self.requests_seen.append((method, path, params))
        base = urlparse(FAKE_URL).path
        if self.timeout_on and path.endswith(self.timeout_on):
            raise requests.exceptions.ReadTimeout("simulated read timeout")
        if path == f"{base}/capabilities":
            return 200, CAPABILITIES % {b"hard": self.hardlimit}, {"Content-Type": "text/xml"}
        if path == f"{base}/sync":
            if self.fail_times > 0:
                self.fail_times -= 1
                return self.fail_status, b"<html>Service overloaded</html>", {"Content-Type": "text/html"}
            code, payload = self.responder(params)
            return code, payload, {"Content-Type": "application/x-votable+xml"}
        job = f"{FAKE_URL}/async/job1"
        if path == f"{base}/async" and method == "POST":
            self.last_async_params = params
            return 303, b"", {"Location": job}
        if path == f"{base}/async/job1" and method == "GET":
            return 200, uws_job(job, self.job_phase, error=self.job_error), {"Content-Type": "text/xml"}
        if path == f"{base}/async/job1" and method == "DELETE":
            return 303, b"", {"Location": f"{FAKE_URL}/async"}
        if path == f"{base}/async/job1/phase":
            if params.get("PHASE") == "ABORT":
                self.job_phase = "ABORTED"
            return 303, b"", {"Location": job}
        if path == f"{base}/async/job1/results/result":
            code, payload = self.responder(getattr(self, "last_async_params", {}))
            return code, payload, {"Content-Type": "application/x-votable+xml"}
        return 404, b"not found", {"Content-Type": "text/plain"}


class _RawBody(io.BytesIO):
    """BytesIO accepting urllib3's ``decode_content`` keyword, as PyVO passes it."""

    def read(self, amt: int | None = -1, decode_content: bool | None = None) -> bytes:  # type: ignore[override]
        return super().read(-1 if amt is None else amt)

    def stream(self, amt: int = 65536, decode_content: bool | None = None) -> Any:
        while True:
            chunk = self.read(amt)
            if not chunk:
                break
            yield chunk


class FakeAdapter(requests.adapters.BaseAdapter):
    """A requests transport adapter that answers from a :class:`FakeTAP`."""

    def __init__(self, server: FakeTAP) -> None:
        super().__init__()
        self.server = server

    def send(self, request: Any, **kwargs: Any) -> requests.Response:  # type: ignore[override]
        body = request.body
        if isinstance(body, bytes):
            body = body.decode()
        code, payload, headers = self.server.handle(request.method, request.url, body)
        resp = requests.Response()
        resp.status_code = code
        resp.headers.update(headers)
        resp.raw = _RawBody(payload)
        resp.url = request.url
        resp.request = request
        resp.reason = {200: "OK", 303: "See Other", 404: "Not Found"}.get(code, "Error")
        resp.encoding = "utf-8"
        return resp

    def close(self) -> None:
        pass
