"""Veri toplayıcılar.

Her toplayıcı aynı imzaya sahip bir `fetch(symbol, start)` fonksiyonu sunar ve
[(tarih, değer), ...] listesi döndürür. Böylece veri çekme betiği kaynağın
ne olduğunu bilmek zorunda kalmaz; yeni kaynak eklemek = yeni bir modül + buraya bir satır.
"""

import datetime as dt
from collections.abc import Callable

from . import binance, defillama, fred, hyperliquid, yahoo

Rows = list[tuple[dt.date, float]]
Fetcher = Callable[[str, dt.date | None], Rows]

FETCHERS: dict[str, Fetcher] = {
    "yahoo": yahoo.fetch,
    "fred": fred.fetch,
    "binance": binance.fetch,
    "binance_funding": binance.fetch_funding,
    "defillama": defillama.fetch,
    "hyperliquid_funding": hyperliquid.fetch,
}
# "derived" kaynağı burada değil: diğer göstergelerden veritabanında hesaplanır (ingest.py).
