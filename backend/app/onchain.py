"""Blokzincir: "Satoshi'nin cüzdanı hareketlendi" haberlerini doğrulamak.

Bitcoin'in ilk bloğunun (genesis) ödül adresi Satoshi Nakamoto'ya aittir. Bu adrese
yıllar içinde binlerce kişi "saygı" ya da şaka amacıyla küçük miktarlarda BTC gönderdi.
Bu yüzden "Satoshi'nin adresinde hareket var" haberleri çıkar. Ama adrese para GİRMESİ,
Satoshi'nin bir şey yaptığı anlamına gelmez. Satoshi'nin hareket etmesi, adresten para
ÇIKMASI demektir ve bu bugüne kadar hiç olmadı.

Kaynak: mempool.space herkese açık API'si (anahtarsız).
"""

import time

import httpx

GENESIS_ADDRESS = "1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa"
API = "https://mempool.space/api"
CACHE_SECONDS = 600
SATS_PER_BTC = 100_000_000

_cache: dict[str, tuple[float, dict]] = {}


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


def genesis_status() -> dict:
    cached = _cache.get(GENESIS_ADDRESS)
    if cached and time.time() - cached[0] < CACHE_SECONDS:
        return cached[1]
    with httpx.Client(timeout=20) as client:
        info = client.get(f"{API}/address/{GENESIS_ADDRESS}")
        info.raise_for_status()
        txs = client.get(f"{API}/address/{GENESIS_ADDRESS}/txs")
        txs.raise_for_status()
    result = parse_address(info.json(), txs.json(), GENESIS_ADDRESS)
    _cache[GENESIS_ADDRESS] = (time.time(), result)
    return result
