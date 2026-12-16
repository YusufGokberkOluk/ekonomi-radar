"""Yahoo Finance: borsa endeksleri, emtia, kurlar, VIX.

Resmi bir API değil (yfinance kütüphanesi web sitesinin verisini okur). Ücretsiz ve
geniş kapsamlı ama zaman zaman bozulabilir; bu yüzden hatalar tek tek yakalanır.
"""

import datetime as dt
import math

import pandas as pd
import yfinance as yf


def fetch(symbol: str, start: dt.date | None) -> list[tuple[dt.date, float]]:
    ticker = yf.Ticker(symbol)
    if start is None:
        df = ticker.history(period="max", interval="1d", auto_adjust=False)
    else:
        df = ticker.history(start=start.isoformat(), interval="1d", auto_adjust=False)
    return parse_history(df)


def parse_history(df: pd.DataFrame | None) -> list[tuple[dt.date, float]]:
    """yfinance tablosundan günlük kapanış fiyatlarını çıkar."""
    if df is None or df.empty or "Close" not in df:
        return []
    rows = []
    for ts, value in df["Close"].items():
        if value is None or not math.isfinite(float(value)):
            continue
        # Yahoo zamanları borsanın yerel saat dilimindedir; sadece tarihi alıyoruz.
        rows.append((pd.Timestamp(ts).date(), float(value)))
    return rows
