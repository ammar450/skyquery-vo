"""Export -> re-import consistency and metadata preservation."""

import json
import zipfile

import numpy as np
import pytest
from astropy.io.votable import parse
from astropy.table import Table
from synthetic import CENTRE, synthetic_table, votable_bytes

from skyquery_vo.exceptions import ExportError
from skyquery_vo.export import export_table, render_reproduce_script
from skyquery_vo.provenance import ProvenanceRecord, identifier_checksum, sha256_file


@pytest.fixture
def result(client, fake_server):
    fake_server.responder = lambda p: (200, votable_bytes(synthetic_table(12, missing_parallax=3)))
    return client.cone_search(CENTRE, 0.1, "fake_gaia", limit=100)


def test_votable_roundtrip_preserves_everything(result, tmp_path):
    path = result.export(tmp_path / "r.vot")
    vot = parse(str(path))
    back = vot.get_first_table().to_table(use_names_over_ids=True)
    t = result.table
    assert back.colnames == t.colnames
    assert np.array_equal(back["source_id"], t["source_id"]) and back["source_id"].dtype == np.int64
    assert back["parallax"].unit == t["parallax"].unit
    assert back["ra"].meta.get("ucd") == "pos.eq.ra;meta.main"
    assert back["source_id"].description == "SYNTHETIC identifier (test fixture)"
    assert int(np.sum(back["parallax"].mask)) == 3
    infos = {i.name: i.value for i in vot.resources[0].infos}
    assert infos["skyquery_query_id"] == result.provenance.query_id
    assert "QUERY_STATUS" not in infos  # we never fabricate a service status
    assert vot.resources[0].type == "results"
    # coordinate system and epoch travel with the file (COOSYS referenced by ra/dec)
    cs = vot.resources[0].coordinate_systems[0]
    assert (cs.system, cs.epoch) == ("ICRS", "J2016.0")
    refs = {f.name: f.ref for f in vot.resources[0].tables[0].fields}
    assert refs["ra"] == refs["dec"] == cs.ID


def test_fits_roundtrip_keeps_units_and_nulls(result, tmp_path):
    path = result.export(tmp_path / "r.fits")
    back = Table.read(path)
    t = result.table
    assert np.array_equal(back["source_id"], t["source_id"])
    assert back["pmra"].unit == t["pmra"].unit
    assert int(np.sum(np.isnan(np.asarray(back["parallax"])) | np.ma.getmaskarray(back["parallax"]))) == 3
    # documented limitation: FITS keeps no UCDs/descriptions
    assert "ucd" not in back["ra"].meta


def test_ecsv_roundtrip(result, tmp_path):
    back = Table.read(result.export(tmp_path / "r.ecsv"), format="ascii.ecsv")
    assert back["parallax"].unit == result.table["parallax"].unit
    assert np.array_equal(back["source_id"], result.table["source_id"])


def test_csv_loses_units_but_keeps_ids(result, tmp_path):
    back = Table.read(result.export(tmp_path / "r.csv"), format="ascii.csv")
    assert back["parallax"].unit is None  # documented limitation
    assert back["source_id"].dtype.kind == "i"
    assert np.array_equal(back["source_id"], result.table["source_id"])
    assert int(np.sum(back["parallax"].mask)) == 3


def test_format_inference_and_errors(tmp_path):
    t = synthetic_table(2)
    assert export_table(t, tmp_path / "a.xml").exists()
    with pytest.raises(ExportError, match="infer"):
        export_table(t, tmp_path / "a.weird")
    with pytest.raises(ExportError, match="Unsupported"):
        export_table(t, tmp_path / "a.vot", format="hdf5")
    export_table(t, tmp_path / "b.csv")
    with pytest.raises(ExportError, match="exists"):
        export_table(t, tmp_path / "b.csv", overwrite=False)


def test_provenance_record(result, tmp_path):
    p = result.save_provenance(tmp_path / "prov.json")
    data = json.loads(p.read_text())
    for key in (
        "query_id",
        "timestamp_utc",
        "target",
        "search_radius",
        "catalogue",
        "service",
        "adql",
        "query_parameters",
        "execution",
        "result",
        "validation",
        "software",
        "citations",
    ):
        assert key in data
    assert data["target"]["frame"] == "icrs"
    assert data["search_radius"] == {"value": 0.1, "unit": "deg", "arcmin": pytest.approx(6.0)}
    assert data["query_parameters"]["maxrec"] == 101 and data["query_parameters"]["limit"] == 100
    assert data["result"]["row_count"] == 12
    assert data["result"]["identifier_sha256"] == identifier_checksum(result.table, "source_id")
    assert data["software"]["pyvo"] and data["software"]["astropy"]
    assert any("Gaia Collaboration" in c for c in data["citations"])
    assert "network" in data["execution"]["timing_note"]
    again = ProvenanceRecord.load(p)
    assert again.query_id == result.provenance.query_id


def test_identifier_checksum_is_order_independent():
    t = synthetic_table(6)
    assert identifier_checksum(t, "source_id") == identifier_checksum(t[::-1], "source_id")
    assert identifier_checksum(t[:0], "source_id") is None
    assert identifier_checksum(t, "missing") is None


def test_bundle_zip(result, tmp_path):
    path = result.save_bundle(tmp_path / "bundle.zip")
    with zipfile.ZipFile(path) as zf:
        names = set(zf.namelist())
        expected = {
            "results.vot",
            "results.csv",
            "results.fits",
            "query.adql",
            "provenance.json",
            "validation_report.json",
            "reproduce.py",
            "README.txt",
            "SHA256SUMS",
        }
        assert names == expected
        zf.extractall(tmp_path / "x")
    # LF line endings on every platform, so `sha256sum -c SHA256SUMS` works (regression: CRLF on Windows)
    for name in ("SHA256SUMS", "README.txt", "query.adql", "reproduce.py", "provenance.json"):
        assert b"\r\n" not in (tmp_path / "x" / name).read_bytes(), name
    sums = (tmp_path / "x" / "SHA256SUMS").read_text().splitlines()
    for line in sums:
        digest, name = line.split("  ")
        assert sha256_file(tmp_path / "x" / name) == digest
    assert (tmp_path / "x" / "query.adql").read_text().strip() == result.adql
    readme = (tmp_path / "x" / "README.txt").read_text()
    assert "NO units" in readme and "parallax" in readme and "mas" in readme
    compile((tmp_path / "x" / "reproduce.py").read_text(), "reproduce.py", "exec")


def test_bundle_directory(result, tmp_path):
    d = result.save_bundle(tmp_path / "bundle_dir")
    assert (d / "reproduce.py").exists() and (d / "validation_report.json").exists()
    rep = json.loads((d / "validation_report.json").read_text())
    assert rep["status"] == "complete"


def test_reproduce_script_contents(result):
    script = render_reproduce_script(result.provenance)
    assert "catalogue='fake_gaia'" in script
    assert "limit=100" in script
    assert repr(result.target.ra_deg) in script
    assert "RECORDED_ROW_COUNT = 12" in script


def test_reproduce_script_runs_against_fake_service(result, tmp_path, monkeypatch, fake_server):
    """Execute the generated script with SkyQuery patched to use the fake server."""
    from synthetic import FakeAdapter

    import skyquery_vo
    from skyquery_vo._http import TimeoutSession

    original = skyquery_vo.SkyQuery

    def patched(**kw):
        s = TimeoutSession(5)
        s.mount("https://fake-tap.example.org", FakeAdapter(fake_server))
        return original(session=s, **kw)

    monkeypatch.setattr(skyquery_vo, "SkyQuery", patched)
    monkeypatch.chdir(tmp_path)
    ns: dict = {"__name__": "__main__"}
    exec(compile(render_reproduce_script(result.provenance), "reproduce.py", "exec"), ns)
    assert (tmp_path / "reproduced.vot").exists()
    assert ns["same_count"] and ns["same_ids"]
