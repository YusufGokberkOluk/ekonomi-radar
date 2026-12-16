"""DefiLlama: stablecoin toplam arzı (anahtarsız, ücretsiz).

Sembol, toplanacak para birimi anahtarıdır (ör. "peggedUSD": dolara endeksli tüm stablecoinler).
"""

import datetime as dt

import httpx

URL = "https://stablecoins.llama.fi/stablecoincharts/all"


def fetch(symbol: str, start: dt.date | None) -> list[tuple[dt.date, float]]:
    resp = httpx.get(URL, timeout=60)
    resp.raise_for_status()
    rows = parse(resp.json(), symbol)
    if start is not None:
        rows = [r for r in rows if r[0] >= start]
    return rows


def parse(data: list[dict], symbol: str) -> list[tuple[dt.date, float]]:
    rows = []
    for item in data:
        value = (item.get("totalCirculatingUSD") or {}).get(symbol)
        if value is None:
            continue
        day = dt.datetime.fromtimestamp(int(item["date"]), tz=dt.timezone.utc).date()
        rows.append((day, float(value)))
    return rows
