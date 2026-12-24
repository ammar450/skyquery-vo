import astropy.units as u
import pytest
from astropy.coordinates import SkyCoord

from skyquery_vo import coordinates as coords
from skyquery_vo.coordinates import Target, parse_coordinates, parse_radius, resolve_name, target_from_input
from skyquery_vo.exceptions import CoordinateError, InvalidInputError, TargetResolutionError


class TestParseCoordinates:
    def test_decimal_degrees(self):
        c = parse_coordinates(56.75, 24.1167)
        assert c.frame.name == "icrs"
        assert c.ra.deg == pytest.approx(56.75)
        assert c.dec.deg == pytest.approx(24.1167)

    def test_sexagesimal_colon_ra_is_hours(self):
        c = parse_coordinates("03:47:00", "+24:07:00")
        assert c.ra.deg == pytest.approx(56.75)
        assert c.dec.deg == pytest.approx(24.116667, abs=1e-6)

    def test_hms_dms_strings(self):
        c = parse_coordinates("03h47m00s", "+24d07m00s")
        assert c.ra.deg == pytest.approx(56.75)

    def test_numeric_strings(self):
        assert parse_coordinates("10.6847", "41.2690").ra.deg == pytest.approx(10.6847)

    def test_quantities(self):
        c = parse_coordinates(1.0 * u.rad, 0.5 * u.rad)
        assert c.ra.deg == pytest.approx(57.29578, rel=1e-6)

    def test_galactic_input_is_transformed_to_icrs(self):
        # Galactic centre: l=0, b=0 -> RA ~ 266.405, Dec ~ -28.936 (ICRS)
        c = parse_coordinates(0.0, 0.0, frame="galactic")
        assert c.frame.name == "icrs"
        assert c.ra.deg == pytest.approx(266.405, abs=1e-3)
        assert c.dec.deg == pytest.approx(-28.936, abs=1e-3)

    @pytest.mark.parametrize("dec", [90.0001, -91, 180])
    def test_invalid_declination(self, dec):
        with pytest.raises(CoordinateError, match="Declination"):
            parse_coordinates(10.0, dec)

    @pytest.mark.parametrize("ra", [-0.1, 360.0, 400])
    def test_invalid_right_ascension(self, ra):
        with pytest.raises(CoordinateError, match="Right ascension"):
            parse_coordinates(ra, 10.0)

    @pytest.mark.parametrize("ra,dec", [("abc", "10"), ("12", "north"), (None, 3)])
    def test_unparseable(self, ra, dec):
        with pytest.raises(CoordinateError):
            parse_coordinates(ra, dec)

    def test_boundaries_accepted(self):
        assert parse_coordinates(0.0, -90.0).dec.deg == -90.0
        assert parse_coordinates(359.9999, 90.0).dec.deg == 90.0


class TestParseRadius:
    def test_float_is_degrees(self):
        assert parse_radius(0.1) == 0.1 * u.deg

    def test_string_with_unit(self):
        assert parse_radius("6 arcmin").to_value(u.deg) == pytest.approx(0.1)

    def test_quantity_converted(self):
        assert parse_radius(30 * u.arcsec).unit == u.deg

    def test_dimensionless_string_uses_default_unit(self):
        assert parse_radius("0.2").to_value(u.deg) == pytest.approx(0.2)

    @pytest.mark.parametrize("bad", [0, -1, 0.01 * u.arcsec])
    def test_too_small(self, bad):
        with pytest.raises(InvalidInputError, match="at least"):
            parse_radius(bad)

    def test_too_large(self):
        with pytest.raises(InvalidInputError, match="exceeds"):
            parse_radius(2 * u.deg)

    def test_custom_maximum(self):
        assert parse_radius(3, max_radius=5 * u.deg) == 3 * u.deg

    @pytest.mark.parametrize("bad", ["6 kg", 5 * u.m, "lots", float("nan")])
    def test_not_an_angle(self, bad):
        with pytest.raises(InvalidInputError):
            parse_radius(bad)


class TestTargets:
    def test_target_dict(self):
        t = Target(coord=SkyCoord(56.75 * u.deg, 24.1167 * u.deg), name="Pleiades", resolver="sesame")
        d = t.to_dict()
        assert d["frame"] == "icrs"
        assert d["ra_hms"].startswith("03:47:00")
        assert d["dec_dms"].startswith("+24:07")
        assert "Pleiades" in str(t)

    def test_from_tuple(self):
        assert target_from_input((56.75, 24.1167)).resolver == "user"

    def test_from_coordinate_string(self):
        t = target_from_input("56.75 +24.1167")
        assert t.name is None and t.ra_deg == pytest.approx(56.75)

    def test_from_comma_string(self):
        assert target_from_input("56.75, 24.1167").dec_deg == pytest.approx(24.1167)

    def test_from_skycoord_in_galactic(self):
        t = target_from_input(SkyCoord(0 * u.deg, 0 * u.deg, frame="galactic"))
        assert t.ra_deg == pytest.approx(266.405, abs=1e-3)

    def test_target_passthrough(self):
        t = Target(coord=SkyCoord(1 * u.deg, 2 * u.deg))
        assert target_from_input(t) is t

    def test_unsupported_type(self):
        with pytest.raises(InvalidInputError):
            target_from_input(42)  # type: ignore[arg-type]

    def test_name_is_resolved(self, monkeypatch):
        calls = []

        def fake_from_name(name, frame="icrs"):
            calls.append(name)
            return SkyCoord(56.75 * u.deg, 24.1167 * u.deg)

        monkeypatch.setattr(coords.SkyCoord, "from_name", staticmethod(fake_from_name))
        monkeypatch.setattr(coords, "_RESOLVER_CACHE", coords._LRU(4))
        t = target_from_input("Pleiades")
        assert t.resolver == "sesame" and t.name == "Pleiades"
        # second call is served from the bounded cache
        resolve_name("pleiades")
        assert calls == ["Pleiades"]

    def test_resolution_failure(self, monkeypatch):
        from astropy.coordinates.name_resolve import NameResolveError

        def boom(name, frame="icrs"):
            raise NameResolveError("Unable to find coordinates for name 'NoSuchObject123'")

        monkeypatch.setattr(coords.SkyCoord, "from_name", staticmethod(boom))
        monkeypatch.setattr(coords, "_RESOLVER_CACHE", coords._LRU(4))
        with pytest.raises(TargetResolutionError, match="does not know") as exc:
            resolve_name("NoSuchObject123")
        assert exc.value.transient is False

    def test_resolver_timeout_is_transient(self, monkeypatch):
        from astropy.coordinates.name_resolve import NameResolveError

        def boom(name, frame="icrs"):
            raise NameResolveError(
                "All Sesame queries failed. Request took longer than the allowed 30.0 seconds"
            )

        monkeypatch.setattr(coords.SkyCoord, "from_name", staticmethod(boom))
        monkeypatch.setattr(coords, "_RESOLVER_CACHE", coords._LRU(4))
        with pytest.raises(TargetResolutionError, match="did not respond") as exc:
            resolve_name("Vega")
        assert exc.value.transient is True

    def test_network_failure_is_reported(self, monkeypatch):
        def boom(name, frame="icrs"):
            raise TimeoutError("timed out")

        monkeypatch.setattr(coords.SkyCoord, "from_name", staticmethod(boom))
        monkeypatch.setattr(coords, "_RESOLVER_CACHE", coords._LRU(4))
        with pytest.raises(TargetResolutionError, match="unreachable"):
            resolve_name("Vega")

    @pytest.mark.parametrize("name", ["", "   ", "x" * 81, "M31; DROP TABLE", "<script>"])
    def test_invalid_names(self, name):
        with pytest.raises(InvalidInputError):
            resolve_name(name)

    def test_lru_evicts(self):
        lru = coords._LRU(2)
        for k in "abc":
            lru.put(k, SkyCoord(1 * u.deg, 1 * u.deg))
        assert lru.get("a") is None and lru.get("c") is not None
