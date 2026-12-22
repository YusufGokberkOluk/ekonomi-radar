"""Blokzincir: "Satoshi'nin cüzdanı hareketlendi" haberlerini doğrulamak.

Bitcoin'in ilk bloğunun (genesis) ödül adresi Satoshi Nakamoto'ya aittir. Bu adrese
yıllar içinde binlerce kişi "saygı" ya da şaka amacıyla küçük miktarlarda BTC gönderdi.
Bu yüzden "Satoshi'nin adresinde hareket var" haberleri çıkar. Ama adrese para GİRMESİ,
Satoshi'nin bir şey yaptığı anlamına gelmez. Satoshi'nin hareket etmesi, adresten para
ÇIKMASI demektir ve bu bugüne kadar hiç olmadı.

Kaynak: mempool.space ve blockstream.info (anahtarsız, aynı veri biçimi). İkisine birden
sorulur, ilk cevap veren kullanılır: mempool.space Render'daki sunucumuza cevap vermiyor.
"""

import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import httpx

GENESIS_ADDRESS = "1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa"
SOURCES = ("https://mempool.space/api", "https://blockstream.info/api")
CACHE_SECONDS = 600
DEADLINE_SECONDS = 8  # toplam bekleme; bu kutu yüzünden sayfa kilitlenmesin
RETRY_SECONDS = 60  # başarısız denemeden sonra kaynaklara yeniden sormadan önce bekle
SATS_PER_BTC = 100_000_000

_cache: dict[str, tuple[float, dict]] = {}
_failed_at: dict[str, float] = {}
_lock = threading.Lock()


def parse_address(data: dict, recent_txs: list[dict], address: str) -> dict:
    chain, mempool = data.get("chain_stats", {}), data.get("mempool_stats", {})
    received = chain.get("funded_txo_sum", 0) + mempool.get("funded_txo_sum", 0)
    spent = chain.get("spent_txo_sum", 0) + mempool.get("spent_txo_sum", 0)
    spent_count = chain.get("spent_txo_count", 0) + mempool.get("spent_txo_count", 0)

    recent = []
    for tx in recent_txs[:10]:
        incoming = sum(o.get("value", 0) for o in tx.get("vout", []) if o.get("scriptpubkey_address") == address)
        outgoing = sum(
            (i.get("prevout") or {}).get("value", 0)
            for i in tx.get("vin", []) if (i.get("prevout") or {}).get("scriptpubkey_address") == address
        )
        status = tx.get("status", {})
        recent.append({
            "txid": tx.get("txid"),
            "confirmed": bool(status.get("confirmed")),
            "block_time": status.get("block_time"),
            "direction": "cikis" if outgoing else "giris",
            "btc": (outgoing or incoming) / SATS_PER_BTC,
        })

    return {
        "address": address,
        "balance_btc": (received - spent) / SATS_PER_BTC,
        "received_btc": received / SATS_PER_BTC,
        "tx_count": chain.get("tx_count", 0) + mempool.get("tx_count", 0),
        "outgoing_count": spent_count,
        "satoshi_moved": spent_count > 0,
        "pending_tx_count": mempool.get("tx_count", 0),
        "recent": recent,
        "explorer_url": f"https://mempool.space/address/{address}",
    }


def _load(api: str, address: str) -> dict:
    with httpx.Client(timeout=5) as client:
        info = client.get(f"{api}/address/{address}")
        info.raise_for_status()
        txs = client.get(f"{api}/address/{address}/txs")
        txs.raise_for_status()
    return parse_address(info.json(), txs.json(), address)


def _first_answer(address: str) -> dict | None:
    """Kaynakların hepsine sor, ilk geçerli cevabı döndür; DEADLINE_SECONDS dolarsa None.

    httpx'in timeout'u toplam süreyi değil her adımı (bağlanma, tek okuma) sınırlar; cevabı
    damla damla gönderen bir sunucu istediği kadar bekletebilir. Bu yüzden istekler ayrı
    iş parçacıklarında çalışır ve toplam süreye burada sınır konur.
    """
    pool = ThreadPoolExecutor(max_workers=len(SOURCES))
    try:
        futures = [pool.submit(_load, api, address) for api in SOURCES]
        for future in as_completed(futures, timeout=DEADLINE_SECONDS):
            if future.exception() is None:
                return future.result()
    except TimeoutError:
        pass
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    return None


def genesis_status() -> dict:
    address = GENESIS_ADDRESS
    with _lock:
        now = time.time()
        cached = _cache.get(address)
        if cached and now - cached[0] < CACHE_SECONDS:
            return cached[1]
        if now - _failed_at.get(address, 0) >= RETRY_SECONDS:
            result = _first_answer(address)
            if result is not None:
                _cache[address] = (time.time(), result)
                return result
            _failed_at[address] = time.time()
    if cached:
        return cached[1]  # kaynaklar kapalı: son başarılı sonuç
    raise httpx.HTTPError("kaynaklar zamanında cevap vermedi, birazdan yeniden deneyin")
