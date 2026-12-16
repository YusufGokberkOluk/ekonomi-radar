"""FRED (St. Louis Fed): ABD faizleri ve makro veriler.

FRED'in grafik CSV çıktısı API anahtarı gerektirmez. İleride çok sayıda seri
çekersek resmi API'ye (ücretsiz anahtar) geçebiliriz.
"""

import csv
import datetime as dt
import io

import httpx

CSV_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv"


def fetch(series_id: str, start: dt.date | None) -> list[tuple[dt.date, float]]:
    params = {"id": series_id}
    if start is not None:
        params["cosd"] = start.isoformat()  # cosd = başlangıç tarihi
    resp = httpx.get(
        CSV_URL,
        params=params,
        # Bağlanamazsa 10 sn'de vazgeç; tüm geçmişi indirmek ise uzun sürebilir.
        timeout=httpx.Timeout(60, connect=10),
        follow_redirects=True,
        headers={"User-Agent": "ekonomi-radar/0.1"},
    )
    resp.raise_for_status()
    return parse_csv(resp.text)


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
