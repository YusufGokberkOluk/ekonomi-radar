"""Ekonomik takvim.

İki kaynak:
1. Merkez bankası toplantıları: Bankaların önceden ilan ettiği takvimler, aşağıda elle
   tutuluyor. Her girişin kaynağı yazılı. Yıl sonunda yeni yılın takvimi eklenmeli.
2. ABD veri açıklamaları (enflasyon, istihdam, büyüme): FRED API'den. Ücretsiz bir API
   anahtarı gerekir (FRED_API_KEY). Anahtar yoksa bu kısım atlanır.
"""

import datetime as dt
import os
import time

import httpx

FOMC_SOURCE = "https://www.federalreserve.gov/newsevents/pressreleases/monetary20261112a.htm"
ECB_SOURCE = "https://www.ecb.europa.eu/press/calendars/mgcgc/html/index.en.html"
TCMB_SOURCE = "https://www.qnbinvest.com.tr/investodak/qnbarastirma/tcmb-2026-2027-faiz-karari-takvimi-aciklandi-yatirimcilar-icin-kritik-tarihler"

# (karar günü, not)
CENTRAL_BANK_MEETINGS: dict[str, dict] = {
    "FOMC": {
        "title": "Fed (FOMC) faiz kararı",
        "country": "ABD",
        "source": FOMC_SOURCE,
        "dates": [
            ("2026-12-09", ""),
            ("2027-01-27", ""), ("2027-03-17", ""), ("2027-04-28", ""), ("2027-06-09", ""),
            ("2027-07-28", ""), ("2027-09-15", ""),
            ("2027-10-27", "Sadece strateji toplantısı, faiz kararı açıklanmayacak"),
            ("2027-11-17", ""),
        ],
    },
    "ECB": {
        "title": "Avrupa Merkez Bankası faiz kararı",
        "country": "Euro Bölgesi",
        "source": ECB_SOURCE,
        "dates": [
            ("2026-12-17", ""),
            ("2027-02-04", ""), ("2027-03-18", ""), ("2027-04-29", ""), ("2027-06-10", ""),
            ("2027-07-22", ""), ("2027-09-09", ""), ("2027-10-28", ""), ("2027-12-16", ""),
        ],
    },
    "TCMB": {
        "title": "TCMB (PPK) faiz kararı",
        "country": "Türkiye",
        # 2027'nin ikinci yarısı henüz bu kaynakta yok; TCMB resmi takviminden eklenmeli.
        "source": TCMB_SOURCE,
        "dates": [
            ("2026-12-10", ""),
            ("2027-01-21", ""), ("2027-03-18", ""), ("2027-04-22", ""), ("2027-06-10", ""),
        ],
    },
}

# FRED "release" kimlikleri: piyasayı en çok oynatan ABD verileri
FRED_RELEASES = {
    10: "ABD enflasyonu (TÜFE / CPI)",
    50: "ABD istihdam raporu (tarım dışı istihdam)",
    53: "ABD büyüme (GSYH)",
    54: "ABD kişisel gelir ve harcama (PCE enflasyonu)",
}
FRED_API = "https://api.stlouisfed.org/fred/release/dates"

_cache: dict[str, tuple[float, list[dict]]] = {}
CACHE_SECONDS = 6 * 3600


def central_bank_events() -> list[dict]:
    events = []
    for code, bank in CENTRAL_BANK_MEETINGS.items():
        for day, note in bank["dates"]:
            events.append({
                "date": dt.date.fromisoformat(day),
                "title": bank["title"],
                "kind": "merkez_bankasi",
                "country": bank["country"],
                "code": code,
                "note": note,
                "source": bank["source"],
            })
    return events


def fred_release_events(api_key: str | None, start: dt.date, end: dt.date) -> list[dict]:
    if not api_key:
        return []
    key = f"{start}:{end}"
    cached = _cache.get(key)
    if cached and time.time() - cached[0] < CACHE_SECONDS:
        return cached[1]
    events = []
    with httpx.Client(timeout=20) as client:
        for release_id, title in FRED_RELEASES.items():
            resp = client.get(FRED_API, params={
                "release_id": release_id, "api_key": api_key, "file_type": "json",
                "realtime_start": start.isoformat(), "realtime_end": end.isoformat(),
                "include_release_dates_with_no_data": "true", "sort_order": "asc",
            })
            resp.raise_for_status()
            events.extend(parse_fred_release_dates(resp.json(), title, start, end))
    _cache[key] = (time.time(), events)
    return events


def parse_fred_release_dates(data: dict, title: str, start: dt.date, end: dt.date) -> list[dict]:
    events = []
    for item in data.get("release_dates", []):
        day = dt.date.fromisoformat(item["date"])
        if start <= day <= end:
            events.append({
                "date": day, "title": title, "kind": "veri", "country": "ABD",
                "code": f"FRED{item.get('release_id', '')}", "note": "",
                "source": "https://fred.stlouisfed.org/releases/calendar",
            })
    return events


def upcoming(days: int = 60, today: dt.date | None = None, api_key: str | None = None) -> dict:
    today = today or dt.date.today()
    end = today + dt.timedelta(days=days)
    api_key = api_key if api_key is not None else os.getenv("FRED_API_KEY")
    events = [e for e in central_bank_events() if today <= e["date"] <= end]
    warning = None
    try:
        events += fred_release_events(api_key, today, end)
    except httpx.HTTPError as exc:
        warning = f"ABD veri takvimi alınamadı: {exc}"
    if not api_key:
        warning = "ABD veri açıklamaları için FRED_API_KEY tanımlanmalı (ücretsiz)."
    events.sort(key=lambda e: (e["date"], e["kind"]))
    return {"from": today, "to": end, "events": events, "warning": warning}
