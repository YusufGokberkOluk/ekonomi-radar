"""Binance: kripto fiyatları (günlük mumlar).

Herkese açık piyasa verisi uç noktası anahtar gerektirmez. data-api.binance.vision
yalnızca piyasa verisi sunan resmi yansıdır; erişilemezse ana API denenir.
Binance verisi Ağustos 2017'den başlar.
"""

import datetime as dt

import httpx

BASE_URLS = ["https://data-api.binance.vision", "https://api.binance.com"]
EARLIEST = dt.date(2017, 1, 1)
DAY_MS = 86_400_000
PAGE_LIMIT = 1000


def fetch(symbol: str, start: dt.date | None) -> list[tuple[dt.date, float]]:
    start_ms = _to_ms(start or EARLIEST)
    last_error: Exception | None = None
    for base in BASE_URLS:
        try:
            return _fetch_all(base, symbol, start_ms)
        except httpx.HTTPError as exc:
            last_error = exc
    raise RuntimeError(f"Binance'e ulaşılamadı: {last_error}")


def _fetch_all(base: str, symbol: str, start_ms: int) -> list[tuple[dt.date, float]]:
    rows: list[tuple[dt.date, float]] = []
    with httpx.Client(timeout=30) as client:
        while True:
            resp = client.get(
                f"{base}/api/v3/klines",
                params={"symbol": symbol, "interval": "1d", "startTime": start_ms, "limit": PAGE_LIMIT},
            )
            resp.raise_for_status()
            batch = resp.json()
            if not batch:
                break
            rows.extend(parse_klines(batch))
            if len(batch) < PAGE_LIMIT:
                break
            start_ms = batch[-1][0] + DAY_MS  # sonraki sayfa
    return rows


def parse_klines(batch: list[list]) -> list[tuple[dt.date, float]]:
    """Her mum: [açılış zamanı(ms), açılış, yüksek, düşük, kapanış, ...]. Kapanışı alıyoruz."""
    return [
        (dt.datetime.fromtimestamp(k[0] / 1000, tz=dt.timezone.utc).date(), float(k[4]))
        for k in batch
    ]


FUTURES_URL = "https://fapi.binance.com/fapi/v1/fundingRate"
FUNDING_EARLIEST = dt.date(2019, 9, 1)
FUNDINGS_PER_YEAR = 3 * 365  # 8 saatte bir ödenir


def fetch_funding(symbol: str, start: dt.date | None) -> list[tuple[dt.date, float]]:
    """Vadeli işlem fonlama oranı: günlük ortalama, yıllıklandırılmış yüzde.

    Ham oran 8 saatlik ve çok küçüktür (ör. 0.0001 = %0,01). Yıllıklandırınca (x3x365)
    "long tutmanın yıllık maliyeti" olarak okunabilir hale gelir (ör. %11).
    """
    start_ms = _to_ms(start or FUNDING_EARLIEST)
    records: list[dict] = []
    with httpx.Client(timeout=30) as client:
        while True:
            resp = client.get(FUTURES_URL, params={"symbol": symbol, "startTime": start_ms, "limit": PAGE_LIMIT})
            resp.raise_for_status()
            batch = resp.json()
            if not batch:
                break
            records.extend(batch)
            if len(batch) < PAGE_LIMIT:
                break
            start_ms = batch[-1]["fundingTime"] + 1
    return parse_funding(records)


def parse_funding(records: list[dict]) -> list[tuple[dt.date, float]]:
    by_day: dict[dt.date, list[float]] = {}
    for r in records:
        day = dt.datetime.fromtimestamp(r["fundingTime"] / 1000, tz=dt.timezone.utc).date()
        by_day.setdefault(day, []).append(float(r["fundingRate"]))
    return [
        (day, sum(rates) / len(rates) * FUNDINGS_PER_YEAR * 100)
        for day, rates in sorted(by_day.items())
    ]


def _to_ms(day: dt.date) -> int:
    return int(dt.datetime(day.year, day.month, day.day, tzinfo=dt.timezone.utc).timestamp() * 1000)
