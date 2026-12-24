"""Completeness and data-quality validation (synthetic fixtures only)."""

import io
import warnings

import numpy as np
import pytest
from astropy.io.votable import parse
from pyvo.dal import DALOverflowWarning, TAPResults
from synthetic import CENTRE, synthetic_table, votable_bytes

from skyquery_vo.queries import build_cone_query
from skyquery_vo.registry import get_catalogue
from skyquery_vo.validation import (
    STATUS_DESCRIPTIONS,
    CompletenessStatus,
    extract_query_status,
    failed_report,
    validate_result,
)

SPEC = get_catalogue("gaia_dr3")


def _query(limit=100, radius=0.1):
    return build_cone_query(SPEC, CENTRE[0], CENTRE[1], radius, limit=limit)


def _validate(xml: bytes, query=None, caught=(), hardlimit=None):
    vot = parse(io.BytesIO(xml))
    table = vot.get_first_table().to_table(use_names_over_ids=True)
    return validate_result(
        table, query=query or _query(), spec=SPEC, votable=vot, caught_warnings=caught, hardlimit=hardlimit
    )


def test_complete():
    _, rep = _validate(votable_bytes(synthetic_table(10)))
    assert rep.status is CompletenessStatus.COMPLETE
    assert rep.is_complete and not rep.overflow_detected and rep.query_status == "OK"


def test_overflow_before_table_is_truncated():
    _, rep = _validate(votable_bytes(synthetic_table(10), status="OVERFLOW"))
    assert rep.status is CompletenessStatus.TRUNCATED
    assert not rep.is_complete
    assert any(i.code == "server_truncation" for i in rep.issues)


def test_overflow_after_table_is_truncated():
    """ESA/DaCHS layout: OK before the TABLE, OVERFLOW after it."""
    _, rep = _validate(votable_bytes(synthetic_table(10), status="OK", trailing_status="OVERFLOW"))
    assert rep.status is CompletenessStatus.TRUNCATED
    assert [i.value for i in rep.query_status_infos] == ["OK", "OVERFLOW"]


def test_overflow_at_root():
    _, rep = _validate(votable_bytes(synthetic_table(4), status="OVERFLOW", position="root"))
    assert rep.status is CompletenessStatus.TRUNCATED
    assert rep.query_status_infos[0].location == "VOTABLE"


def test_missing_status_is_unknown_not_complete():
    _, rep = _validate(votable_bytes(synthetic_table(10), status=None))
    assert rep.status is CompletenessStatus.UNKNOWN
    assert rep.query_status is None
    assert any(i.code == "query_status_missing" for i in rep.issues)


def test_probe_row_means_user_limited_and_is_trimmed():
    table, rep = _validate(votable_bytes(synthetic_table(11)), query=_query(limit=10))
    assert rep.status is CompletenessStatus.USER_LIMITED
    assert rep.probe_row_returned and len(table) == 10 and rep.row_count == 10


def test_probe_row_with_overflow_is_user_limited():
    table, rep = _validate(votable_bytes(synthetic_table(11), status="OVERFLOW"), query=_query(limit=10))
    assert rep.status is CompletenessStatus.USER_LIMITED and len(table) == 10


def test_exactly_limit_rows_is_complete():
    """N rows with limit N: the probe row did not come back, so nothing more matches."""
    _, rep = _validate(votable_bytes(synthetic_table(10)), query=_query(limit=10))
    assert rep.status is CompletenessStatus.COMPLETE


def test_empty():
    _, rep = _validate(votable_bytes(synthetic_table(0)))
    assert rep.status is CompletenessStatus.EMPTY and rep.is_complete


def test_error_status_is_failed():
    _, rep = _validate(votable_bytes(synthetic_table(2), status="ERROR"))
    assert rep.status is CompletenessStatus.FAILED


def test_hardlimit_reached_without_overflow_is_unknown():
    _, rep = _validate(votable_bytes(synthetic_table(50)), query=_query(limit=100), hardlimit=50)
    assert rep.status is CompletenessStatus.UNKNOWN
    assert any(i.code == "hardlimit_reached" for i in rep.issues)


def test_pyvo_warning_alone_counts_as_overflow_evidence():
    w = warnings.WarningMessage(DALOverflowWarning("Results truncated"), DALOverflowWarning, "f", 1)
    _, rep = _validate(votable_bytes(synthetic_table(5)), caught=[w])
    assert rep.status is CompletenessStatus.TRUNCATED
    assert rep.overflow_evidence[0].startswith("DALOverflowWarning")


class TestRowCountRegression:
    """Regression test: identical row counts, different completeness.

    The two SYNTHETIC fixture files contain the same five rows and differ only
    in one ``QUERY_STATUS`` INFO element.  Any check based on the number of
    returned rows (or on HTTP success) must classify them identically, which
    is wrong for one of them.
    """

    def _load(self, fixtures_dir, name):
        vot = parse(str(fixtures_dir / name))
        return vot, vot.get_first_table().to_table(use_names_over_ids=True)

    def test_same_rows_different_status(self, fixtures_dir):
        vot_ok, t_ok = self._load(fixtures_dir, "synthetic_complete_5rows.vot")
        vot_of, t_of = self._load(fixtures_dir, "synthetic_overflow_5rows.vot")

        # Naive evidence is identical...
        assert len(t_ok) == len(t_of) == 5
        assert np.array_equal(t_ok["source_id"], t_of["source_id"])

        # ...but the validator distinguishes them.
        q = _query(limit=100)
        _, rep_ok = validate_result(t_ok, query=q, spec=SPEC, votable=vot_ok)
        _, rep_of = validate_result(t_of, query=q, spec=SPEC, votable=vot_of)
        assert rep_ok.status is CompletenessStatus.COMPLETE
        assert rep_of.status is CompletenessStatus.TRUNCATED

    def test_pyvo_status_and_warning_behaviour(self, fixtures_dir):
        """Document what the installed PyVO reports for the same two files.

        PyVO reads the *last* QUERY_STATUS, so it sees OVERFLOW.  When the
        row count equals the client's MAXREC, PyVO deliberately does not
        warn; the status INFO is then the only evidence of truncation.
        """
        for name, expected in [
            ("synthetic_complete_5rows.vot", "OK"),
            ("synthetic_overflow_5rows.vot", "OVERFLOW"),
        ]:
            vot, _ = self._load(fixtures_dir, name)
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always")
                res = TAPResults(vot, url="synthetic://")
                res.check_overflow_warning(5)  # what TAPQuery.execute() does with maxrec=5
            assert res.query_status == expected
            assert not [w for w in caught if issubclass(w.category, DALOverflowWarning)]

        vot, _ = self._load(fixtures_dir, "synthetic_overflow_5rows.vot")
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            TAPResults(vot, url="synthetic://").check_overflow_warning(None)
        assert [w for w in caught if issubclass(w.category, DALOverflowWarning)]


class TestQualityChecks:
    def test_missing_parallax_is_info(self):
        _, rep = _validate(votable_bytes(synthetic_table(20, missing_parallax=3)))
        assert rep.missing_values["parallax"] == 3
        issue = next(i for i in rep.issues if i.column == "parallax")
        assert issue.severity == "info"
        assert rep.status is CompletenessStatus.COMPLETE

    def test_missing_optional_column_is_warning(self):
        _, rep = _validate(votable_bytes(synthetic_table(5, drop_columns=["ruwe"])))
        assert rep.status is CompletenessStatus.VALIDATION_WARNING
        assert any(i.code == "missing_column" and i.column == "ruwe" for i in rep.issues)

    def test_missing_required_column_is_error(self):
        _, rep = _validate(votable_bytes(synthetic_table(5, drop_columns=["dec"])))
        err = next(i for i in rep.issues if i.column == "dec")
        assert err.severity == "error" and rep.status is CompletenessStatus.VALIDATION_WARNING

    def test_duplicates(self):
        _, rep = _validate(votable_bytes(synthetic_table(10, duplicate_ids=2)))
        dup = next(i for i in rep.issues if i.code == "duplicate_identifiers")
        assert dup.count == 3

    def test_invalid_coordinates(self):
        _, rep = _validate(votable_bytes(synthetic_table(10, bad_coordinates=2)))
        assert next(i for i in rep.issues if i.code == "invalid_coordinates").count == 2

    def test_outside_cone(self):
        _, rep = _validate(votable_bytes(synthetic_table(10, radius_deg=0.5)), query=_query(radius=0.1))
        assert any(i.code == "outside_cone" for i in rep.issues)

    def test_unit_scale_mismatch(self):
        _, rep = _validate(votable_bytes(synthetic_table(5, unit_overrides={"parallax": "arcsec"})))
        assert any(i.code == "unit_scale_mismatch" and i.column == "parallax" for i in rep.issues)

    def test_unit_not_equivalent(self):
        _, rep = _validate(votable_bytes(synthetic_table(5, unit_overrides={"phot_g_mean_mag": "Jy"})))
        assert any(i.code == "unit_mismatch" for i in rep.issues)

    def test_missing_unit(self):
        _, rep = _validate(votable_bytes(synthetic_table(5, unit_overrides={"pmra": None})))
        assert any(i.code == "missing_unit" and i.column == "pmra" for i in rep.issues)

    def test_equivalent_unit_spelling_is_fine(self):
        _, rep = _validate(votable_bytes(synthetic_table(5, unit_overrides={"pmra": "mas.yr**-1"})))
        assert not [i for i in rep.issues if i.column == "pmra"]

    def test_large_identifiers_keep_precision(self):
        table, _ = _validate(votable_bytes(synthetic_table(3)))
        assert table["source_id"].dtype == np.int64
        assert int(table["source_id"][1]) == 65225812899613312 + 1024
        assert int(table["source_id"][1]) > 2**53

    def test_identifier_dtype_warning(self):
        t = synthetic_table(3)
        t["source_id"] = t["source_id"].astype(float)
        _, rep = validate_result(t, query=_query(), spec=SPEC)
        assert any(i.code == "identifier_dtype" for i in rep.issues)


def test_extract_query_status_locations():
    vot = parse(io.BytesIO(votable_bytes(synthetic_table(2), status="OK", trailing_status="OVERFLOW")))
    infos = extract_query_status(vot)
    assert [i.value for i in infos] == ["OK", "OVERFLOW"]
    assert all(i.location.startswith("RESOURCE[0]") for i in infos)


def test_failed_report():
    rep = failed_report(TimeoutError("slow"), query=_query(limit=7))
    assert rep.status is CompletenessStatus.FAILED and rep.user_limit == 7
    assert "TimeoutError" in rep.issues[0].message
    assert rep.to_dict()["is_complete_within_query"] is False


def test_report_serialisation_and_text():
    _, rep = _validate(votable_bytes(synthetic_table(10), status="OVERFLOW"))
    d = rep.to_dict()
    assert d["status"] == "truncated" and d["overflow_detected"] is True
    assert "Truncated by the service" in d["description"]
    text = str(rep)
    assert "truncated" in text and "OVERFLOW" in text
    assert rep.warnings


def test_every_status_is_described():
    assert set(STATUS_DESCRIPTIONS) == set(CompletenessStatus)


@pytest.mark.parametrize("status", ["OK", "OVERFLOW"])
def test_real_esa_fixture_layout(fixtures_dir, status):
    """Recorded *real* ESA Gaia Archive responses (see tests/fixtures/README.md)."""
    name = "esa_pleiades_r0.05_ok.vot" if status == "OK" else "esa_pleiades_r0.05_maxrec20.vot"
    vot = parse(str(fixtures_dir / name))
    table = vot.get_first_table().to_table(use_names_over_ids=True)
    q = build_cone_query(SPEC, 56.75, 24.1167, 0.05, limit=2000)
    _, rep = validate_result(table, query=q, spec=SPEC, votable=vot)
    if status == "OK":
        assert rep.status is CompletenessStatus.COMPLETE and rep.row_count == 87
    else:
        assert rep.status is CompletenessStatus.TRUNCATED and rep.row_count == 20
        assert [i.value for i in rep.query_status_infos] == ["OK", "OVERFLOW"]
