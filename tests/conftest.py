"""Shared fixtures.  Network access is never needed outside tests/live."""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from synthetic import FAKE_URL, FakeAdapter, FakeTAP, synthetic_table, votable_bytes

from skyquery_vo import CATALOGUES, SkyQuery
from skyquery_vo._http import TimeoutSession
from skyquery_vo.registry import CatalogueSpec

FIXTURES = Path(__file__).parent / "fixtures"


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if os.environ.get("SKYQUERY_LIVE_TESTS") == "1":
        return
    skip = pytest.mark.skip(reason="live VO tests are opt-in: set SKYQUERY_LIVE_TESTS=1")
    for item in items:
        if "live" in item.keywords:
            item.add_marker(skip)


@pytest.fixture
def fixtures_dir() -> Path:
    return FIXTURES


@pytest.fixture
def fake_spec() -> Iterator[CatalogueSpec]:
    """Register a catalogue pointing at the fake TAP endpoint."""
    base = CATALOGUES["gaia_dr3"]
    from dataclasses import replace

    spec = replace(base, id="fake_gaia", service_url=FAKE_URL, title="SYNTHETIC fake Gaia service")
    CATALOGUES["fake_gaia"] = spec
    yield spec
    CATALOGUES.pop("fake_gaia", None)


@pytest.fixture
def fake_server() -> FakeTAP:
    server = FakeTAP()
    server.responder = lambda params: (200, votable_bytes(synthetic_table(10)))
    return server


@pytest.fixture
def client(fake_server: FakeTAP, fake_spec: CatalogueSpec, monkeypatch: pytest.MonkeyPatch) -> SkyQuery:
    session = TimeoutSession(5.0)
    session.mount("https://fake-tap.example.org", FakeAdapter(fake_server))
    monkeypatch.setattr("skyquery_vo._http._sleep", lambda s: None)  # no real waits on retry
    return SkyQuery(session=session, retries=2, timeout=5.0)
