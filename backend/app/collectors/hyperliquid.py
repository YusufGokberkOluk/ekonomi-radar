"""Hyperliquid: BTC sürekli vadeli kontrat fonlama oranı.

Neden Binance değil? Binance vadeli işlem API'si ABD'deki sunuculara kapalı (HTTP 451);
saatlik veri çekme işi GitHub Actions'ta, yani ABD'de çalışıyor. Hyperliquid
merkeziyetsiz bir borsa, herkese açık API'sinde coğrafi engel yok.

Fonlama aralığı ilk dönemde 8 saat, sonra 1 saat oldu. Her kaydın kendi aralığı
(bir önceki kayıttan bu yana geçen süre) ile yıllıklandırılır, sonra günlük ortalama alınır.
Sonuç: "long pozisyon tutmanın yıllık maliyeti", yüzde olarak (ör. %11).
"""

import datetime as dt

import httpx

URL = "https://api.hyperliquid.xyz/info"
EARLIEST = dt.date(2023, 5, 1)
HOURS_PER_YEAR = 24 * 365
MAX_PAGES = 200


def fetch(coin: str, start: dt.date | None) -> list[tuple[dt.date, float]]:
    start_ms = _to_ms(start or EARLIEST)
    records: list[dict] = []
    with httpx.Client(timeout=httpx.Timeout(30, connect=10)) as client:
        for _ in range(MAX_PAGES):
            resp = client.post(URL, json={"type": "fundingHistory", "coin": coin, "startTime": start_ms})
            resp.raise_for_status()
            batch = resp.json()
            if not batch:
                break
            records.extend(batch)
            next_ms = int(batch[-1]["time"]) + 1
            if next_ms <= start_ms:
                break
            start_ms = next_ms
    return parse(records)


def parse(records: list[dict]) -> list[tuple[dt.date, float]]:
    rows = sorted(((int(r["time"]), float(r["fundingRate"])) for r in records), key=lambda x: x[0])
    by_day: dict[dt.date, list[float]] = {}
    for i, (ms, rate) in enumerate(rows):
        # Aralık: önceki ve sonraki kayda uzaklığın küçüğü. 8 saatten 1 saate geçişte
        # sınırdaki kayıt da doğru aralıkla yıllıklandırılır.
        gaps = [abs(ms - rows[j][0]) / 3_600_000 for j in (i - 1, i + 1) if 0 <= j < len(rows)]
        hours = min(gaps) if gaps else 1.0
        hours = min(max(round(hours), 1), 8)  # boşluklarda aralığı abartma
        annual = rate * (HOURS_PER_YEAR / hours) * 100
        day = dt.datetime.fromtimestamp(ms / 1000, tz=dt.timezone.utc).date()
        by_day.setdefault(day, []).append(annual)
    return [(day, sum(v) / len(v)) for day, v in sorted(by_day.items())]


def _to_ms(day: dt.date) -> int:
    return int(dt.datetime(day.year, day.month, day.day, tzinfo=dt.timezone.utc).timestamp() * 1000)
