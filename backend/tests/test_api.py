import datetime as dt

import pytest
from fastapi.testclient import TestClient

from app import ingest, onchain
from app.api import app, get_session
from app.indicators import IndicatorSpec

SPEC = IndicatorSpec("TEST", "Test Endeksi", "borsa", "fake", "SYM", "puan", "açıklama")


@pytest.fixture
def client(session_factory):
    with session_factory() as s:
        ind = ingest.sync_catalog(s, [SPEC])["TEST"]
        ingest.upsert_observations(
            s, ind.id, [(dt.date(2024, 1, 1), 100.0), (dt.date(2024, 1, 2), 110.0), (dt.date(2024, 1, 3), 99.0)]
        )

    def override():
        with session_factory() as s:
            yield s

    app.dependency_overrides[get_session] = override
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_indicators_summary(client):
    data = client.get("/api/indicators").json()
    assert len(data) == 1
    item = data[0]
    assert item["code"] == "TEST"
    assert item["last_value"] == 99.0
    assert item["prev_value"] == 110.0
    assert item["change_pct"] == pytest.approx(-10.0)
    assert item["observations"] == 3


def test_series_with_date_filter_and_case_insensitive_code(client):
    data = client.get("/api/indicators/test/series", params={"start": "2024-01-02"}).json()
    assert [p["value"] for p in data["points"]] == [110.0, 99.0]


def test_unknown_indicator_returns_404(client):
    assert client.get("/api/indicators/YOK/series").status_code == 404
    assert client.get("/api/indicators/YOK/moves").status_code == 404


def test_overview_returns_only_computable_horizons(client):
    item = client.get("/api/overview").json()[0]
    assert item["code"] == "TEST" and item["last_value"] == 99.0
    # 3 günlük veriyle haftalık/aylık değişim hesaplanamaz; sadece günlük döner
    assert [m["horizon"] for m in item["moves"]] == ["1G"]
    daily = item["moves"][0]
    assert daily["change"] == pytest.approx(-10.0) and daily["unit"] == "%"
    assert daily["z"] is None  # 3 günlük geçmişle oynaklık hesaplanamaz


def test_historical_moves_endpoint(client):
    data = client.get("/api/indicators/TEST/moves", params={"horizon": "1G", "direction": "down"}).json()
    assert data["unit"] == "%" and [m["date"] for m in data["moves"]] == ["2024-01-03"]
    assert client.get("/api/indicators/TEST/moves", params={"horizon": "5Y"}).status_code == 422


def test_rates_report_basis_points(session_factory):
    spec = IndicatorSpec("R", "Faiz", "faiz", "fake", "X", "yuzde", "")
    with session_factory() as s:
        ind = ingest.sync_catalog(s, [spec])["R"]
        ingest.upsert_observations(s, ind.id, [(dt.date(2024, 1, 1), 5.07), (dt.date(2024, 1, 2), 5.08)])

    def override():
        with session_factory() as s:
            yield s

    app.dependency_overrides[get_session] = override
    try:
        item = TestClient(app).get("/api/indicators").json()[0]
    finally:
        app.dependency_overrides.clear()
    assert item["change_pct"] is None and item["change_bp"] == 1.0


def test_genesis_is_served_from_database(client, session_factory, monkeypatch):
    assert client.get("/api/onchain/genesis").status_code == 503
    status = onchain.parse_address({"chain_stats": {"tx_count": 7}}, [], onchain.GENESIS_ADDRESS)
    monkeypatch.setattr(onchain, "fetch_status", lambda address: status)
    with session_factory() as s:
        onchain.refresh(s)
    data = client.get("/api/onchain/genesis").json()
    assert data["tx_count"] == 7 and data["updated_at"].endswith("Z")
