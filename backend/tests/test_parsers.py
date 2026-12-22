"""Toplayıcıların ham veriyi doğru ayrıştırdığını, internete çıkmadan test eder."""

import datetime as dt

import httpx
import pandas as pd
import pytest

from app.collectors import binance, fred, us_rates, yahoo


def test_fred_skips_missing_values():
    text = "observation_date,DGS10\n2024-01-02,3.95\n2024-01-03,.\n2024-01-04,\n2024-01-05,4.05\n"
    assert fred.parse_csv(text) == [
        (dt.date(2024, 1, 2), 3.95),
        (dt.date(2024, 1, 5), 4.05),
    ]


@pytest.fixture
def fred_http(monkeypatch):
    """httpx.get yerine sıradaki sahte yanıtı döndürür; istekleri ve beklemeleri kaydeder."""
    responses, calls, waits = [], [], []

    def fake_get(url, params, **kwargs):
        calls.append((url, params))
        item = responses.pop(0)
        if isinstance(item, Exception):
            raise item
        status, body = item
        return httpx.Response(status, text=body, request=httpx.Request("GET", url, params=params))

    monkeypatch.setattr(fred.httpx, "get", fake_get)
    monkeypatch.setattr(fred.time, "sleep", waits.append)
    monkeypatch.delenv("FRED_API_KEY", raising=False)
    monkeypatch.setattr(fred, "_unreachable", False)
    return responses, calls, waits


CSV_OK = (200, "observation_date,T10Y2Y\n2026-12-18,0.55\n")


def test_fred_uses_official_api_when_key_is_set(fred_http, monkeypatch):
    responses, calls, _ = fred_http
    monkeypatch.setenv("FRED_API_KEY", "gizli")
    responses.append((200, '{"observations": [{"date": "2026-12-17", "value": "."},'
                           ' {"date": "2026-12-18", "value": "0.55"}]}'))
    assert fred.fetch("T10Y2Y", dt.date(2026, 12, 8)) == [(dt.date(2026, 12, 18), 0.55)]
    [(url, params)] = calls
    assert url == fred.API_URL
    assert params["series_id"] == "T10Y2Y" and params["observation_start"] == "2026-12-08"


def test_fred_retries_temporary_errors(fred_http):
    responses, calls, waits = fred_http
    responses += [(403, ""), httpx.ConnectTimeout("zaman aşımı"), CSV_OK]
    assert fred.fetch("T10Y2Y", None) == [(dt.date(2026, 12, 18), 0.55)]
    assert [url for url, _ in calls] == [fred.CSV_URL] * 3
    assert waits == [5, 15]


def test_fred_gives_up_after_last_attempt(fred_http):
    responses, calls, _ = fred_http
    responses += [(403, "")] * 3
    with pytest.raises(fred.FredError, match="HTTP 403"):
        fred.fetch("T10Y2Y", None)
    assert len(calls) == 3


@pytest.mark.parametrize("status,attempts", [(400, 1), (500, 3)])
def test_fred_error_never_contains_api_key(fred_http, monkeypatch, status, attempts):
    responses, calls, _ = fred_http
    monkeypatch.setenv("FRED_API_KEY", "gizli")
    responses += [(status, "")] * attempts
    with pytest.raises(fred.FredError) as err:
        fred.fetch("T10Y2Y", None)
    assert "gizli" not in str(err.value) and len(calls) == attempts


def test_fred_falls_back_to_original_publisher(fred_http, monkeypatch):
    responses, calls, waits = fred_http
    rows = [(dt.date(2026, 12, 18), 0.55)]
    monkeypatch.setitem(us_rates.BACKUPS, "T10Y2Y", lambda start: rows)
    responses += [(403, "")] * 4
    assert fred.fetch("T10Y2Y", dt.date(2026, 12, 8)) == rows
    assert len(calls) == 3 and waits == [5, 15]
    # FRED'in kapalı olduğu anlaşıldı: sonraki seri beklemeden tek kez dener
    assert fred.fetch("T10Y2Y", dt.date(2026, 12, 8)) == rows
    assert len(calls) == 4 and waits == [5, 15]


def test_fred_without_backup_still_fails(fred_http):
    responses, _, _ = fred_http
    responses += [(403, "")] * 3
    with pytest.raises(fred.FredError):
        fred.fetch("M2SL", dt.date(2026, 12, 8))


def test_treasury_column_and_difference():
    text = 'Date,"2 Yr","10 Yr"\n12/21/2026,4.86,5.02\n12/18/2026,,5.00\n'
    assert us_rates.parse_treasury(text, "10 Yr") == [
        (dt.date(2026, 12, 21), 5.02), (dt.date(2026, 12, 18), 5.00)]
    assert us_rates.parse_treasury(text, "10 Yr", minus="2 Yr") == [(dt.date(2026, 12, 21), 0.16)]
    assert us_rates.parse_treasury("", "10 Yr") == []


def test_treasury_survives_missing_new_year_file(monkeypatch):
    class NewYear(dt.date):
        @classmethod
        def today(cls):
            return cls(2027, 1, 2)

    def fake_get(url, params, **kwargs):
        ok = "/2026/" in url
        return httpx.Response(200 if ok else 404, text='Date,"2 Yr"\n12/31/2026,4.80\n' if ok else "",
                              request=httpx.Request("GET", url))

    monkeypatch.setattr(us_rates.dt, "date", NewYear)
    monkeypatch.setattr(us_rates.httpx, "get", fake_get)
    assert us_rates.BACKUPS["DGS2"](NewYear(2026, 12, 21)) == [(dt.date(2026, 12, 31), 4.80)]


def test_effr_carries_value_over_weekend():
    data = {"refRates": [{"effectiveDate": "2026-12-21", "percentRate": 4.10},
                         {"effectiveDate": "2026-12-18", "percentRate": 4.14}]}
    assert us_rates.parse_effr(data) == [
        (dt.date(2026, 12, 18), 4.14), (dt.date(2026, 12, 19), 4.14),
        (dt.date(2026, 12, 20), 4.14), (dt.date(2026, 12, 21), 4.10)]
    assert us_rates.parse_effr({"refRates": []}) == []


def test_binance_uses_close_price_and_utc_date():
    # [açılış zamanı(ms), açılış, yüksek, düşük, kapanış, hacim, ...]
    batch = [
        [1704067200000, "42283.58", "44184.10", "42180.77", "44179.55", "27174.29"],  # 2024-01-01
        [1704153600000, "44179.55", "45879.63", "44148.34", "44946.91", "65146.40"],  # 2024-01-02
    ]
    assert binance.parse_klines(batch) == [
        (dt.date(2024, 1, 1), 44179.55),
        (dt.date(2024, 1, 2), 44946.91),
    ]


def test_yahoo_drops_nan_and_keeps_local_date():
    idx = pd.DatetimeIndex(
        ["2024-01-02 00:00", "2024-01-03 00:00", "2024-01-04 00:00"], tz="Europe/Istanbul"
    )
    df = pd.DataFrame({"Close": [100.0, float("nan"), 102.5]}, index=idx)
    assert yahoo.parse_history(df) == [
        (dt.date(2024, 1, 2), 100.0),
        (dt.date(2024, 1, 4), 102.5),
    ]


def test_yahoo_empty_frame():
    assert yahoo.parse_history(pd.DataFrame()) == []
    assert yahoo.parse_history(None) == []
