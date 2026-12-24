from dataclasses import replace

import astropy.units as u
import pytest

from skyquery_vo.exceptions import InvalidInputError, UnknownCatalogueError
from skyquery_vo.queries import SEPARATION_COLUMN, _num, build_cone_query
from skyquery_vo.registry import CATALOGUES, get_catalogue, list_catalogues

SPEC = get_catalogue("gaia_dr3")


def test_basic_cone_query():
    q = build_cone_query(SPEC, 56.75, 24.1167, 0.1 * u.deg, limit=500)
    assert q.adql.startswith("SELECT TOP 501\n")
    assert "FROM gaiadr3.gaia_source" in q.adql
    assert "1 = CONTAINS(POINT('ICRS', ra, dec), CIRCLE('ICRS', 56.75, 24.1167, 0.1))" in q.adql
    assert f"AS {SEPARATION_COLUMN}" in q.adql
    assert q.adql.rstrip().endswith("ORDER BY ang_sep ASC")
    assert q.limit == 500 and q.probe_limit == 501
    assert "SELECT *" not in q.adql


def test_radius_units_are_converted():
    q = build_cone_query(SPEC, 10, -5, 6 * u.arcmin, limit=10)
    assert q.radius_deg == pytest.approx(0.1)
    assert "CIRCLE('ICRS', 10, -5, 0.1)" in q.adql


def test_float_radius_is_degrees():
    assert build_cone_query(SPEC, 10, 5, 0.25, limit=10).radius_deg == 0.25


def test_default_limit():
    assert build_cone_query(SPEC, 1, 1, 0.1).limit == SPEC.default_limit


def test_without_ordering():
    assert "ORDER BY" not in build_cone_query(SPEC, 1, 1, 0.1, limit=5, order_by_distance=False).adql


def test_column_subset_keeps_required():
    q = build_cone_query(SPEC, 1, 1, 0.1, limit=5, columns=["g_mag"])
    assert q.columns == ("source_id", "ra", "dec", "phot_g_mean_mag", SEPARATION_COLUMN)


def test_column_by_remote_name():
    q = build_cone_query(SPEC, 1, 1, 0.1, limit=5, columns=["parallax_error"])
    assert "parallax_error" in q.columns


def test_unknown_column():
    with pytest.raises(InvalidInputError, match="Unknown column"):
        build_cone_query(SPEC, 1, 1, 0.1, columns=["phot_g_mean_mag; DROP"])


def test_mag_limit():
    q = build_cone_query(SPEC, 1, 1, 0.1, limit=5, mag_limit=18)
    assert "AND phot_g_mean_mag <= 18" in q.adql
    assert q.mag_limit == 18.0


@pytest.mark.parametrize("bad", [-10, 40, float("nan")])
def test_bad_mag_limit(bad):
    with pytest.raises(InvalidInputError):
        build_cone_query(SPEC, 1, 1, 0.1, mag_limit=bad)


@pytest.mark.parametrize("limit", [0, -5, SPEC.max_limit + 1, 2.5, "100", True])
def test_bad_limits(limit):
    with pytest.raises(InvalidInputError):
        build_cone_query(SPEC, 1, 1, 0.1, limit=limit)


@pytest.mark.parametrize("ra,dec", [(-1, 0), (360, 0), (0, 91)])
def test_bad_centre(ra, dec):
    with pytest.raises(InvalidInputError):
        build_cone_query(SPEC, ra, dec, 0.1)


@pytest.mark.parametrize("radius", [0, -0.1, 200])
def test_bad_radius(radius):
    with pytest.raises(InvalidInputError):
        build_cone_query(SPEC, 1, 1, radius)


def test_numbers_have_no_exponent_or_locale():
    assert _num(1e-7) == "0.0000001"
    assert _num(-24.5) == "-24.5"
    assert _num(0.0) == "0"
    with pytest.raises(InvalidInputError):
        _num(float("inf"))


def test_identifiers_are_checked():
    evil = replace(SPEC, table="gaiadr3.gaia_source; DELETE")
    with pytest.raises(InvalidInputError, match="identifier"):
        build_cone_query(evil, 1, 1, 0.1)


def test_query_dict_roundtrip():
    d = build_cone_query(SPEC, 1, 2, 0.1, limit=3).to_dict()
    assert d["probe_limit"] == 4 and d["columns"][-1] == SEPARATION_COLUMN


class TestRegistry:
    def test_catalogues_listed(self):
        ids = [c.id for c in list_catalogues()]
        assert ids[0] == "gaia_dr3" and "gaia_dr3_gavo" in ids

    def test_unknown_catalogue(self):
        with pytest.raises(UnknownCatalogueError, match="Available catalogues"):
            get_catalogue("sdss_dr99")

    def test_spec_passthrough(self):
        assert get_catalogue(SPEC) is SPEC

    def test_required_columns(self):
        for spec in CATALOGUES.values():
            required = {c.name for c in spec.columns if c.required}
            assert {spec.id_column, spec.ra_column, spec.dec_column} <= required

    def test_column_lookup(self):
        assert SPEC.column("g_mag").name == "phot_g_mean_mag"
        assert SPEC.column("phot_g_mean_mag").key == "g_mag"
        assert SPEC.column("nope") is None

    def test_to_dict_has_citation(self):
        d = SPEC.to_dict()
        assert "Gaia Collaboration" in d["citation"] and d["schema_verified"] is True
        assert all(c.schema_verified for c in list_catalogues())  # both verified live on 2026-12-24

    def test_discover_services_with_stub(self):
        from skyquery_vo.registry import discover_tap_services

        class Rec:
            ivoid = "ivo://example/tap"
            res_title = "Example TAP"
            access_url = "https://example.org/tap"
            res_description = "desc"

        found = discover_tap_services(
            "gaia", registry_search=lambda **kw: [Rec(), Rec(), Rec()], max_results=2
        )
        assert len(found) == 2 and found[0].to_dict()["access_url"] == "https://example.org/tap"

    def test_discover_services_failure(self):
        from skyquery_vo.exceptions import ServiceError
        from skyquery_vo.registry import discover_tap_services

        def boom(**kw):
            raise ConnectionError("down")

        with pytest.raises(ServiceError, match="Registry"):
            discover_tap_services("gaia", registry_search=boom)
