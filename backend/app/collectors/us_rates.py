"""FRED'e ulaşılamadığında kullanılan yedek: ABD faizlerini asıl yayıncısından alır.

- ABD Hazine Bakanlığı: 2 ve 10 yıllık faiz, 10 yıllık reel faiz (yıl başına bir CSV)
- New York Fed: gerçekleşen politika faizi (EFFR)

Anahtar gerekmez. 2025-2026'nın ~490 ortak gününde FRED ile birebir aynı değerler görüldü.
"""

import csv
import datetime as dt
import io
from collections.abc import Callable

import httpx

TREASURY_URL = (
    "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/"
    "daily-treasury-rates.csv/{year}/all"
)
NYFED_URL = "https://markets.newyorkfed.org/api/rates/unsecured/effr/search.json"
NOMINAL, REAL = "daily_treasury_yield_curve", "daily_treasury_real_yield_curve"

Rows = list[tuple[dt.date, float]]


def fetch_fed_funds(start: dt.date) -> Rows:
    today = dt.date.today()
    resp = _get(NYFED_URL, {"startDate": start.isoformat(), "endDate": today.isoformat()})
    return parse_effr(resp.json())


def parse_effr(data: dict) -> Rows:
    """FRED'in DFF serisi hafta sonu ve tatilde önceki değeri taşır; aynısını yapıyoruz."""
    known = {dt.date.fromisoformat(r["effectiveDate"]): float(r["percentRate"]) for r in data["refRates"]}
    if not known:
        return []
    rows: Rows = []
    day, last = min(known), max(known)
    while day <= last:
        rows.append((day, known.get(day, rows[-1][1] if rows else 0.0)))
        day += dt.timedelta(days=1)
    return rows


def _treasury(kind: str, column: str, minus: str | None = None) -> Callable[[dt.date], Rows]:
    def fetch(start: dt.date) -> Rows:
        rows: Rows = []
        for year in range(start.year, dt.date.today().year + 1):
            try:
                resp = _get(TREASURY_URL.format(year=year),
                            {"type": kind, "field_tdr_date_value": str(year), "_format": "csv"})
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code == 404 and year > start.year:
                    continue  # yılın ilk iş gününe kadar yeni yılın dosyası yok
                raise
            rows += parse_treasury(resp.text, column, minus)
        return sorted(r for r in rows if r[0] >= start)
    return fetch


def parse_treasury(text: str, column: str, minus: str | None = None) -> Rows:
    """`column` sütunu; `minus` verilirse iki sütunun farkı (ör. 10 yıllık - 2 yıllık)."""
    rows: Rows = []
    for row in csv.DictReader(io.StringIO(text)):
        value, base = row[column], row[minus] if minus else "0"
        if value and base:
            day = dt.datetime.strptime(row["Date"], "%m/%d/%Y").date()
            rows.append((day, round(float(value) - float(base), 2)))
    return rows


def _get(url: str, params: dict[str, str]) -> httpx.Response:
    resp = httpx.get(url, params=params, timeout=httpx.Timeout(30, connect=10),
                     follow_redirects=True, headers={"User-Agent": "ekonomi-radar/0.1"})
    resp.raise_for_status()
    return resp


# FRED seri kodu -> yedek. HYSPREAD, FEDBS ve M2'nin yedeği yok.
BACKUPS: dict[str, Callable[[dt.date], Rows]] = {
    "DFF": fetch_fed_funds,
    "DGS2": _treasury(NOMINAL, "2 Yr"),
    "DGS10": _treasury(NOMINAL, "10 Yr"),
    "T10Y2Y": _treasury(NOMINAL, "10 Yr", minus="2 Yr"),
    "DFII10": _treasury(REAL, "10 YR"),
}
