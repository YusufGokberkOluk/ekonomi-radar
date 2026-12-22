"""FRED (St. Louis Fed): ABD faizleri ve makro veriler.

Varsayılan yol, anahtar istemeyen grafik CSV çıktısı. FRED bu yolda GitHub Actions'tan gelen
istekleri zaman zaman 403 ile reddediyor (Aralık 2026'da ~2,5 gün sürdü). Bu durumda önce
yeniden denenir, sonra varsa yedek kaynağa geçilir (us_rates.py).
İsteğe bağlı: FRED_API_KEY tanımlıysa CSV yerine resmi API kullanılır.
"""

import csv
import datetime as dt
import io
import os
import time

import httpx

from . import us_rates

API_URL = "https://api.stlouisfed.org/fred/series/observations"
CSV_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv"
RETRY_WAITS = (5, 15)  # geçici hatada denemeler arası bekleme (sn): toplam 3 deneme
# 403: CSV yolunda geçici engelleme. 429: çok sık istek. 5xx: sunucu sorunu.
RETRY_STATUSES = {403, 429, 500, 502, 503, 504}

_unreachable = False  # bir seride tüm denemeler tükendiyse kalan serilerde bekleyip durma


class FredError(RuntimeError):
    """FRED'den veri alınamadı.

    Mesajda istek adresi bilerek yok: adres API anahtarını içerir, hata mesajı ise
    veritabanına yazılıp herkese açık API'de (last_error) görünür.
    """


def fetch(series_id: str, start: dt.date | None) -> list[tuple[dt.date, float]]:
    try:
        return _fetch_fred(series_id, start)
    except FredError as exc:
        backup = us_rates.BACKUPS.get(series_id)
        if backup is None or start is None:  # yedek sadece son günleri tamamlamak için
            raise
        try:
            rows = backup(start)
        except Exception as backup_exc:
            raise FredError(f"{exc}; yedek kaynak da başarısız: {type(backup_exc).__name__}") from backup_exc
        print(f"  YEDEK {exc}; asıl yayıncıdan alındı")
        return rows


def _fetch_fred(series_id: str, start: dt.date | None) -> list[tuple[dt.date, float]]:
    api_key = os.getenv("FRED_API_KEY", "").strip()
    if api_key:
        params = {"series_id": series_id, "api_key": api_key, "file_type": "json"}
        if start is not None:
            params["observation_start"] = start.isoformat()
        return parse_json(_get(API_URL, params, series_id).json())
    params = {"id": series_id}
    if start is not None:
        params["cosd"] = start.isoformat()  # cosd = başlangıç tarihi
    return parse_csv(_get(CSV_URL, params, series_id).text)


def _get(url: str, params: dict[str, str], series_id: str) -> httpx.Response:
    """İsteği gönder; geçici hatalarda bekleyip yeniden dene."""
    global _unreachable
    for wait in (None,) if _unreachable else (*RETRY_WAITS, None):  # None: son deneme
        try:
            resp = httpx.get(
                url,
                params=params,
                # Bağlanamazsa 10 sn'de vazgeç; tüm geçmişi indirmek ise uzun sürebilir.
                timeout=httpx.Timeout(60, connect=10),
                follow_redirects=True,
                headers={"User-Agent": "ekonomi-radar/0.1"},
            )
        except httpx.TransportError as exc:
            problem, retry = type(exc).__name__, True
        else:
            if resp.is_success:
                _unreachable = False
                return resp
            problem, retry = f"HTTP {resp.status_code}", resp.status_code in RETRY_STATUSES
            if resp.status_code == 400 and "api_key" in params:
                problem += " (FRED_API_KEY geçersiz olabilir)"
        if not retry:
            break
        if wait is None:
            _unreachable = True
            break
        time.sleep(wait)
    raise FredError(f"FRED {series_id} alınamadı: {problem}")


def parse_json(data: dict) -> list[tuple[dt.date, float]]:
    """Resmi API yanıtı. Eksik günler burada da '.' ile gösterilir."""
    return [
        (dt.date.fromisoformat(item["date"]), float(item["value"]))
        for item in data["observations"]
        if item["value"] not in ("", ".")
    ]


def parse_csv(text: str) -> list[tuple[dt.date, float]]:
    """İlk sütun tarih, ikinci sütun değer. FRED eksik günleri '.' ile gösterir."""
    reader = csv.reader(io.StringIO(text))
    next(reader, None)  # başlık satırı
    rows = []
    for row in reader:
        if len(row) < 2:
            continue
        raw_date, raw_value = row[0].strip(), row[1].strip()
        if raw_value in ("", "."):
            continue
        try:
            rows.append((dt.date.fromisoformat(raw_date), float(raw_value)))
        except ValueError:
            continue
    return rows
