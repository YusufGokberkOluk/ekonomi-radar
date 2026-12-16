"""Toplayıcıların ham veriyi doğru ayrıştırdığını, internete çıkmadan test eder."""

import datetime as dt

import pandas as pd

from app.collectors import binance, fred, yahoo


def test_fred_skips_missing_values():
    text = "observation_date,DGS10\n2024-01-02,3.95\n2024-01-03,.\n2024-01-04,\n2024-01-05,4.05\n"
    assert fred.parse_csv(text) == [
        (dt.date(2024, 1, 2), 3.95),
        (dt.date(2024, 1, 5), 4.05),
    ]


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
