"""Büyük resim, takvim, olaylar, blokzincir, özet ve yeni toplayıcılar."""

import datetime as dt

import httpx
import numpy as np
import pandas as pd
import pytest

from app import big_picture as bp
from app import econ_calendar, ingest, onchain, services, summary
from app.collectors import binance, defillama
from app.events import EVENTS
from app.indicators import CATALOG, IndicatorSpec


def flat(value, days=800, end="2026-12-04"):
    idx = pd.date_range(end=end, periods=days, freq="D")
    return pd.Series(float(value), index=idx)


def ramp(start, stop, days=800, end="2026-12-04"):
    idx = pd.date_range(end=end, periods=days, freq="D")
    return pd.Series(np.linspace(start, stop, days), index=idx)


# --- Büyük resim ---

def test_monetary_policy_expects_cuts_when_2y_below_policy_rate():
    p = bp.monetary_policy({"FEDFUNDS": flat(5.25), "US2Y": flat(4.0)})
    assert p["tone"] == "olumlu" and "indirim" in p["status"]


def test_monetary_policy_expects_hikes():
    p = bp.monetary_policy({"FEDFUNDS": flat(3.0), "US2Y": flat(4.0)})
    assert p["tone"] == "olumsuz"


def test_yield_curve_recently_uninverted_is_flagged():
    curve = pd.concat([flat(-0.5, 400, end="2025-12-01"), flat(0.3, 300)])
    p = bp.yield_curve({"US10Y2Y": curve})
    assert p["status"] == "Ters eğri yakın zamanda düzeldi"


@pytest.mark.parametrize("vix,hy,status", [(13, 3.0, "Sakin"), (19, 3.0, "Normal"),
                                            (25, 3.0, "Gergin"), (14, 8.0, "Yüksek stres")])
def test_stress_levels(vix, hy, status):
    assert bp.stress({"VIX": flat(vix), "HYSPREAD": flat(hy)})["status"] == status


def test_dollar_strength_against_200_day_average():
    p = bp.dollar({"DXY": ramp(95, 110, days=250)})
    assert p["tone"] == "olumsuz"


def test_build_skips_missing_pillars_and_summarizes():
    result = bp.build({"VIX": flat(13), "HYSPREAD": flat(3.0), "DXY": ramp(110, 95, days=250), "REAL10Y": flat(0.2)})
    assert [p["key"] for p in result["pillars"]] == ["dolar", "stres", "reel_faiz"]
    assert result["overall"] == "Riskli varlıklar için ortam destekleyici"


# --- Takvim ---

def test_calendar_filters_window_and_warns_without_key():
    data = econ_calendar.upcoming(days=10, today=dt.date(2026, 12, 5), api_key="")
    assert [(e["date"], e["code"]) for e in data["events"]] == [
        (dt.date(2026, 12, 9), "FOMC"), (dt.date(2026, 12, 10), "TCMB")]
    assert "FRED_API_KEY" in data["warning"]


def test_fred_release_dates_parsing():
    payload = {"release_dates": [{"release_id": 10, "date": "2026-12-10"}, {"release_id": 10, "date": "2027-03-01"}]}
    events = econ_calendar.parse_fred_release_dates(payload, "CPI", dt.date(2026, 12, 1), dt.date(2026, 12, 31))
    assert [e["date"] for e in events] == [dt.date(2026, 12, 10)] and events[0]["kind"] == "veri"


# --- Olaylar ---

def test_events_are_unique_and_reference_known_indicators():
    codes = {s.code for s in CATALOG}
    assert len({e.slug for e in EVENTS}) == len(EVENTS)
    for e in EVENTS:
        assert set(e.focus) <= codes, e.slug


# --- Toplayıcılar ---

def test_defillama_parse_picks_symbol():
    data = [{"date": "1704067200", "totalCirculatingUSD": {"peggedUSD": 1.5e11}},
            {"date": "1704153600", "totalCirculatingUSD": {"peggedEUR": 1e8}}]
    assert defillama.parse(data, "peggedUSD") == [(dt.date(2024, 1, 1), 1.5e11)]


def test_funding_is_daily_average_annualized():
    day_ms = 1704067200000
    records = [{"fundingTime": day_ms + h * 3600_000, "fundingRate": r}
               for h, r in [(0, "0.0001"), (8, "0.0002"), (16, "0.0003")]]
    [(day, value)] = binance.parse_funding(records)
    assert day == dt.date(2024, 1, 1)
    assert value == pytest.approx(0.0002 * 3 * 365 * 100)


# --- Türetilmiş gösterge ---

def test_derived_ratio_uses_last_known_denominator(session):
    specs = [IndicatorSpec("A", "A", "borsa", "fake", "x", "puan", ""),
             IndicatorSpec("B", "B", "kur", "fake", "x", "try", ""),
             IndicatorSpec("AB", "A/B", "borsa", "derived", "A/B", "usd", "")]
    inds = ingest.sync_catalog(session, specs)
    d = dt.date
    ingest.upsert_observations(session, inds["A"].id, [(d(2024, 1, 1), 100.0), (d(2024, 1, 3), 120.0)])
    ingest.upsert_observations(session, inds["B"].id, [(d(2024, 1, 1), 10.0), (d(2024, 1, 2), 20.0)])
    assert ingest.compute_derived(session, "A/B", None) == [(d(2024, 1, 1), 10.0), (d(2024, 1, 3), 6.0)]


# --- Blokzincir ---

def test_genesis_incoming_is_not_satoshi_moving():
    addr = onchain.GENESIS_ADDRESS
    info = {"chain_stats": {"funded_txo_sum": 5_000_000_000, "spent_txo_sum": 0, "spent_txo_count": 0, "tx_count": 3},
            "mempool_stats": {}}
    txs = [{"txid": "t1", "status": {"confirmed": True, "block_time": 1},
            "vin": [{"prevout": {"scriptpubkey_address": "baska", "value": 999}}],
            "vout": [{"scriptpubkey_address": addr, "value": 1000}]}]
    r = onchain.parse_address(info, txs, addr)
    assert r["balance_btc"] == 50 and r["satoshi_moved"] is False
    assert r["recent"][0]["direction"] == "giris" and r["recent"][0]["btc"] == 0.00001


def test_genesis_outgoing_sets_moved_flag():
    info = {"chain_stats": {"funded_txo_sum": 10, "spent_txo_sum": 10, "spent_txo_count": 1, "tx_count": 2}}
    assert onchain.parse_address(info, [], onchain.GENESIS_ADDRESS)["satoshi_moved"] is True


GENESIS_INFO = {"chain_stats": {"funded_txo_sum": 100, "tx_count": 1}}


REAL_CLIENT = httpx.Client


def genesis_transport(monkeypatch, handler):
    monkeypatch.setattr(onchain.httpx, "Client",
                        lambda **kw: REAL_CLIENT(transport=httpx.MockTransport(handler), **kw))


def test_genesis_is_stored_from_second_source_when_first_fails(session, monkeypatch):
    def handler(request):
        if request.url.host == "blockstream.info":
            raise httpx.ConnectTimeout("kapalı")
        return httpx.Response(200, json=[] if request.url.path.endswith("/txs") else GENESIS_INFO)

    genesis_transport(monkeypatch, handler)
    assert onchain.load(session) is None
    onchain.refresh(session)
    onchain.refresh(session)  # ikinci kez: aynı satır güncellenir
    data = onchain.load(session)
    assert data["tx_count"] == 1 and data["updated_at"].tzinfo is not None


def test_genesis_failure_keeps_last_data_and_does_not_fail_ingest(session, monkeypatch, capsys):
    genesis_transport(monkeypatch, lambda r: httpx.Response(200, json=[] if r.url.path.endswith("/txs") else GENESIS_INFO))
    onchain.refresh(session)
    genesis_transport(monkeypatch, lambda r: httpx.Response(403))
    with pytest.raises(onchain.OnchainError):
        onchain.refresh(session)
    ingest.refresh_genesis(session)
    assert "HATA  GENESIS" in capsys.readouterr().out
    assert onchain.load(session)["tx_count"] == 1


def test_genesis_stops_reading_a_dripping_response(monkeypatch):
    class Drip(httpx.SyncByteStream):
        def __iter__(self):
            while True:
                yield b" "

    genesis_transport(monkeypatch, lambda r: httpx.Response(200, stream=Drip()))
    monkeypatch.setattr(onchain, "DEADLINE_SECONDS", 0.05)
    with pytest.raises(onchain.OnchainError, match="ReadTimeout"):
        onchain.fetch_status(onchain.GENESIS_ADDRESS)


# --- Özet ---

def test_summary_is_generated_once_per_data_date(session, monkeypatch):
    calls = []
    monkeypatch.setattr(summary, "generate", lambda payload: calls.append(payload) or "Özet metni")
    day = dt.date(2026, 12, 5)
    first = summary.get_or_create(session, day, lambda: {"x": 1})
    second = summary.get_or_create(session, day, lambda: {"x": 2})
    assert first["text"] == second["text"] == "Özet metni"
    assert len(calls) == 1  # ikinci istek veritabanından geldi, API çağrılmadı


def test_summary_reports_missing_credentials(session, monkeypatch):
    def boom(payload):
        raise TypeError("Could not resolve authentication method. Expected api_key to be set")
    monkeypatch.setattr(summary, "generate", boom)
    r = summary.get_or_create(session, dt.date(2026, 12, 5), lambda: {})
    assert r["available"] is False and "ANTHROPIC_API_KEY" in r["reason"]


def test_summary_payload_keeps_only_notable_moves():
    item = {"name": "BTC", "last_date": "2026-12-05", "last_value": 1.0, "recent_peak": None,
            "moves": [{"label": "1 gün", "change": -1, "unit": "%", "z": -0.5, "level": "normal", "rank": 9,
                       "count_all": 8, "history_start": None, "last_seen": None},
                      {"label": "1 hafta", "change": -25, "unit": "%", "z": -4.4, "level": "sira_disi", "rank": 11,
                       "count_all": 10, "history_start": None, "last_seen": None}]}
    payload = summary.build_payload([item], {"overall": "x", "pillars": []})
    [notable] = payload["dikkat_ceken_hareketler"]
    assert [m["label"] for m in notable["hareketler"]] == ["1 hafta"]


# --- Servisler: anlık görüntü (snapshot) ---

def test_snapshot_skips_stale_indicators_and_adds_forward_change(session):
    specs = [IndicatorSpec("X", "X", "borsa", "fake", "x", "puan", ""),
             IndicatorSpec("OLD", "Eski", "borsa", "fake", "x", "puan", "")]
    inds = ingest.sync_catalog(session, specs)
    days = pd.date_range("2020-01-01", periods=200, freq="D")
    ingest.upsert_observations(session, inds["X"].id, [(d.date(), 100.0 + i) for i, d in enumerate(days)])
    ingest.upsert_observations(session, inds["OLD"].id, [(dt.date(2019, 1, 1), 1.0)])
    services.clear_cache()
    items = services.snapshot(session, dt.date(2020, 3, 1))
    assert [i["code"] for i in items] == ["X"]
    assert items[0]["last_date"] == dt.date(2020, 3, 1)
    assert items[0]["after_change"] == pytest.approx((190 / 160 - 1) * 100)


def test_hyperliquid_funding_annualizes_by_interval():
    from app.collectors import hyperliquid

    day_ms = 1_700_000_000_000 - 1_700_000_000_000 % 86_400_000
    # Gerçekteki sıra: önce 8 saatlik dönem, sonra saatlik
    eight_hourly = [{"time": day_ms + h * 8 * 3_600_000, "fundingRate": "0.0001"} for h in range(3)]
    hourly = [{"time": day_ms + 86_400_000 + h * 3_600_000, "fundingRate": "0.0000125"} for h in range(24)]
    rows = hyperliquid.parse(hourly + eight_hourly)
    assert len(rows) == 2
    # 0,00125%/saat ve 0,01%/8 saat: ikisi de yıllık %10,95
    assert rows[0][1] == pytest.approx(10.95)
    assert rows[1][1] == pytest.approx(10.95)
