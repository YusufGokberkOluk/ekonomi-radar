"""Blokzincir: "Satoshi'nin cüzdanı hareketlendi" haberlerini doğrulamak.

Bitcoin'in ilk bloğunun (genesis) ödül adresi Satoshi Nakamoto'ya aittir. Bu adrese
yıllar içinde binlerce kişi "saygı" ya da şaka amacıyla küçük miktarlarda BTC gönderdi.
Bu yüzden "Satoshi'nin adresinde hareket var" haberleri çıkar. Ama adrese para GİRMESİ,
Satoshi'nin bir şey yaptığı anlamına gelmez. Satoshi'nin hareket etmesi, adresten para
ÇIKMASI demektir ve bu bugüne kadar hiç olmadı.

Kaynak: blockstream.info, olmazsa mempool.space (anahtarsız, aynı veri biçimi).
İki site de Render'daki sunucumuza cevap vermiyor. Bu yüzden veriyi API değil, GitHub Actions'taki
veri çekme işi (ingest.py) alıp veritabanına yazar; API sadece veritabanından okur.
"""

import datetime as dt
import json
import time

import httpx
from sqlalchemy.orm import Session

from .models import OnchainStatus

GENESIS_ADDRESS = "1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa"
SOURCES = ("https://blockstream.info/api", "https://mempool.space/api")
DEADLINE_SECONDS = 40  # bir kaynağa ayrılan toplam süre
SATS_PER_BTC = 100_000_000


class OnchainError(RuntimeError):
    """Hiçbir kaynaktan veri alınamadı."""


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


def _get_json(client: httpx.Client, url: str, deadline: float):
    """httpx'in timeout'u her okumayı ayrı ayrı sınırlar; cevabı damla damla gönderen bir
    sunucu işi saatlerce bekletebilir. Toplam süreyi bu yüzden kendimiz kontrol ediyoruz."""
    body = bytearray()
    with client.stream("GET", url) as resp:
        resp.raise_for_status()
        for chunk in resp.iter_bytes():
            body += chunk
            if time.monotonic() > deadline:
                raise httpx.ReadTimeout("toplam süre doldu")
    return json.loads(body)


def fetch_status(address: str) -> dict:
    problems = []
    for api in SOURCES:
        deadline = time.monotonic() + DEADLINE_SECONDS
        try:
            with httpx.Client(timeout=10) as client:
                info = _get_json(client, f"{api}/address/{address}", deadline)
                txs = _get_json(client, f"{api}/address/{address}/txs", deadline)
            return parse_address(info, txs, address)
        except (httpx.HTTPError, ValueError) as exc:
            problems.append(f"{api}: {type(exc).__name__}")
    raise OnchainError("; ".join(problems))


def refresh(session: Session, address: str = GENESIS_ADDRESS) -> dict:
    """Güncel durumu çekip veritabanına yaz (veri çekme işi çağırır)."""
    status = fetch_status(address)
    now = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
    session.merge(OnchainStatus(address=address, data=json.dumps(status), fetched_at=now))
    session.commit()
    return status


def load(session: Session, address: str = GENESIS_ADDRESS) -> dict | None:
    """Veritabanındaki son durum; hiç çekilmediyse None."""
    row = session.get(OnchainStatus, address)
    if row is None:
        return None
    return {**json.loads(row.data), "updated_at": row.fetched_at.replace(tzinfo=dt.timezone.utc)}
