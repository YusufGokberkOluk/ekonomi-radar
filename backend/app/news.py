"""Haber akışları: Türk ekonomi basınından başlıklar + piyasa bağlamı.

Her haber için:
- başlık, kısa özet (en fazla ~260 karakter), fotoğraf, kaynak ve orijinal habere bağlantı
  (haberin tamamı kopyalanmaz; okuyucu kaynağa yönlendirilir),
- haberde geçen piyasalar (Bitcoin, altın, dolar, borsa...) -> gösterge kodları.
  Arayüz bu kodlarla haberin yanına "bu hareket tarihte ne kadar nadir?" bilgisini koyar.

Akışlar 10 dakikada bir, ilk istek geldiğinde yenilenir (ayrı bir zamanlayıcı gerekmez).
Elle yenilemek için:  python -m app.news

Güvenlik: Akışlar dış kaynaklı, güvenilmeyen XML. Python 3.13'ün expat'ı "milyar kahkaha"
saldırısına karşı korumalı, ElementTree dış varlıkları (XXE) çözmez; ayrıca varlık
tanımı (<!ENTITY) içeren belgeleri hiç işlemiyoruz.
"""

import datetime as dt
import email.utils
import html
import re
import threading
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import httpx
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .indicators import CATALOG_BY_CODE
from .models import NewsItem
from .turkish import lower_tr


@dataclass(frozen=True)
class Feed:
    key: str
    name: str
    url: str
    category: str = "ekonomi"


FEEDS: list[Feed] = [
    Feed("bloomberght", "Bloomberg HT", "https://www.bloomberght.com/rss"),
    Feed("trt", "TRT Haber", "https://www.trthaber.com/ekonomi_articles.rss"),
    Feed("dunya", "Dünya", "https://www.dunya.com/rss"),
    Feed("haberturk", "Habertürk", "https://www.haberturk.com/rss/ekonomi.xml"),
    Feed("ntv", "NTV", "https://www.ntv.com.tr/ekonomi.rss"),
    # Google Haberler: kripto gündemi (fotoğrafsız, kaynak adı her haberde ayrı)
    Feed("gn-kripto", "Google Haberler",
         "https://news.google.com/rss/search?q=bitcoin+OR+kripto+when:2d&hl=tr&gl=TR&ceid=TR:tr", "kripto"),
]

REFRESH_MINUTES = 10
KEEP_DAYS = 14
SUMMARY_CHARS = 260
MAX_TAGS = 3
USER_AGENT = "Mozilla/5.0 (compatible; ekonomi-radar/0.3)"

# Haberde geçen ifadeler -> gösterge kodu. Metin Türkçe küçük harfe çevrilip aranır.
# Bilinçli olarak dar tutuldu: "milyar dolar" dolar kuru haberi değildir, "altında" altın değildir.
TAG_PATTERNS: dict[str, str] = {
    # Genel kripto haberleri için piyasanın göstergesi Bitcoin
    "BTC": r"\bbitcoin|\bbtc\b|\bkripto ?para|\bkripto piyasa",
    "ETH": r"\bethereum|\beth\b|\bether\b",
    "STABLES": r"stablecoin|\btether\b|\busdt\b",
    "GOLD": r"\b(gram |ons |çeyrek )?altın(?!d[ae]\b|a\b|dan\b| (ödül|madalya|çağ|kural|vuruş|top|küre|portakal|kalp))",
    "SILVER": r"\bgümüş",
    "BRENT": r"\bpetrol(?! ofisi)|\bbrent\b",
    "NATGAS": r"doğal ?gaz",
    "COPPER": r"\bbakır",
    "USDTRY": r"dolar/tl|dolar kuru|döviz kur|döviz piyasa|\bdövizde|türk lirası|\bdolar(ın)? (yükseliş|düşüş|güne|haftaya|rekor|zirve)",
    "DXY": r"dolar endeksi|\bdxy\b",
    "EURUSD": r"euro/dolar|eur/usd|\bparite",
    # "borsada" tek başına metal/emtia borsası da olabilir; Borsa İstanbul'u ima eden kalıplar
    "BIST100": r"borsa istanbul|\bbist\b|bist ?100|\bborsa (güne|günü|haftaya|haftayı|yükseliş|düşüş|rekor|endeks)"
               r"|\bborsada (gün|yükseliş|düşüş|satış|rekor|sert)",
    "SP500": r"s&p ?500|wall street|dow jones|abd borsa",
    "NASDAQ": r"\bnasdaq",
    "DAX": r"\bdax\b|avrupa borsa",
    "NIKKEI": r"\bnikkei|japon(ya)? borsa|tokyo borsa",
    "SHANGHAI": r"şanghay|shanghai|çin borsa",
    "FEDFUNDS": r"\bfed\b|\bfed'|federal reserve|\bpowell",
    "US10Y": r"abd.{0,25}tahvil|amerikan tahvil|\btreasury|hazine tahvil",
    "VIX": r"\bvix\b|korku endeksi",
    "USDJPY": r"\bjapon yeni|dolar/yen|\byen\b",
}
_TAG_RE = {code: re.compile(p) for code, p in TAG_PATTERNS.items()}

# Etiketin kategorisi haberin üst başlığını (kicker) belirler
KICKER_BY_CATEGORY = {
    "kripto": "kripto", "kur": "doviz", "emtia": "emtia", "borsa": "borsa",
    "faiz": "faiz", "risk": "piyasalar", "likidite": "piyasalar",
}


def tag_text(text: str) -> list[str]:
    """Metinde geçen göstergeler, ilk geçiş sırasına göre (en fazla MAX_TAGS)."""
    low = lower_tr(text)
    found = []
    for code, rx in _TAG_RE.items():
        m = rx.search(low)
        if m:
            found.append((m.start(), code))
    return [code for _, code in sorted(found)][:MAX_TAGS]


def kicker_for(tags: list[str], default: str) -> str:
    for code in tags:
        spec = CATALOG_BY_CODE.get(code)
        if spec:
            return KICKER_BY_CATEGORY.get(spec.category, default)
    return default


# --- Ayrıştırma ---

def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def _child(el: ET.Element, name: str) -> ET.Element | None:
    for c in el:
        if _local(c.tag) == name:
            return c
    return None


def _children(el: ET.Element, name: str) -> list[ET.Element]:
    return [c for c in el if _local(c.tag) == name]


def _text(el: ET.Element | None) -> str:
    # itertext: bazı akışlar (Dünya) metni bir <img> öğesinin arkasına koyar
    return "".join(el.itertext()).strip() if el is not None else ""


_TAG_STRIP = re.compile(r"<[^>]+>")
_IMG_SRC = re.compile(r"<img[^>]+src=[\"']([^\"']+)[\"']", re.I)
_SPACES = re.compile(r"\s+")


def clean_html(raw: str) -> str:
    text = html.unescape(_TAG_STRIP.sub(" ", html.unescape(raw or "")))
    return _SPACES.sub(" ", text).strip()


def truncate(text: str, limit: int = SUMMARY_CHARS) -> str:
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0].rstrip(",.;:")
    return cut + "…"


def _is_url(url: str | None) -> bool:
    return bool(url) and url.startswith(("https://", "http://"))


def _first_image(item: ET.Element, html_parts: list[str]) -> str | None:
    """Haberin fotoğrafı: önce akışın açıkça verdiği görsel, yoksa özet HTML'indeki ilk <img>."""
    media = []
    for el in item:
        name = _local(el.tag)
        if name == "group":  # <media:group><media:content .../></media:group>
            media.extend(c for c in el if _local(c.tag) == "content")
        elif name == "content" and el.get("url"):
            media.append(el)
    for el in media:
        kind = el.get("medium") or (el.get("type") or "image/").split("/")[0]
        if kind == "image" and _is_url(el.get("url")):
            return el.get("url")
    for el in _children(item, "enclosure"):
        if _is_url(el.get("url")) and (el.get("type") or "image/").startswith("image/"):
            return el.get("url")
    for el in _children(item, "link"):  # Atom: <link rel="enclosure" href=...>
        if el.get("rel") == "enclosure" and _is_url(el.get("href")):
            return el.get("href")
    img = _child(item, "image")  # Habertürk: <image>url</image>
    if img is not None and _is_url(_text(img)):
        return _text(img)
    for el in _children(item, "thumbnail"):
        if _is_url(el.get("url")):
            return el.get("url")
    for part in html_parts:
        m = _IMG_SRC.search(html.unescape(part or ""))
        if m and _is_url(m.group(1)):
            return m.group(1)
    return None


def parse_date(raw: str) -> dt.datetime | None:
    raw = (raw or "").strip()
    if not raw:
        return None
    try:
        d = email.utils.parsedate_to_datetime(raw)
    except (TypeError, ValueError):
        try:
            d = dt.datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            return None
    if d.tzinfo is not None:
        d = d.astimezone(dt.timezone.utc).replace(tzinfo=None)
    return d


def parse_feed(data: bytes | str, feed: Feed) -> list[dict]:
    """RSS 2.0 ya da Atom belgesini haber sözlüklerine çevirir. Bozuk öğeler atlanır.

    Bayt olarak verilirse XML bildirimindeki karakter kodlaması (ör. ISO-8859-9) kullanılır."""
    raw = data.encode("utf-8") if isinstance(data, str) else data
    if b"<!ENTITY" in raw:
        raise ValueError("Varlık tanımı içeren akış reddedildi")
    root = ET.fromstring(raw)
    if _local(root.tag) == "rss":
        channel = _child(root, "channel")
        entries = _children(channel, "item") if channel is not None else []
    else:
        entries = _children(root, "entry")

    items = []
    for e in entries:
        title_raw = _text(_child(e, "title"))
        link = _text(_child(e, "link"))
        if not link:
            for el in _children(e, "link"):
                if el.get("rel") in (None, "alternate") and el.get("href"):
                    link = el.get("href")
                    break
        description = _text(_child(e, "description")) or _text(_child(e, "summary"))
        content_el = _child(e, "content")
        content = _text(content_el) if content_el is not None and not content_el.get("url") else ""
        published = parse_date(_text(_child(e, "pubDate")) or _text(_child(e, "published")) or _text(_child(e, "updated")))
        title = clean_html(title_raw)
        if not title or not _is_url(link) or published is None:
            continue

        source_name = feed.name
        src = _child(e, "source")  # Google Haberler: asıl yayıncı
        if src is not None and _text(src):
            source_name = _text(src)
            suffix = f" - {source_name}"
            if title.endswith(suffix):
                title = title[: -len(suffix)].strip()

        summary = clean_html(description) or clean_html(content)
        if feed.key.startswith("gn-") or summary.startswith(title):
            summary = ""  # Google Haberler özeti sadece başlığın tekrarı
        tags = tag_text(f"{title} {summary}")
        items.append({
            "link": link[:1000],
            "source": feed.key,
            "source_name": source_name[:100],
            "category": kicker_for(tags, feed.category),
            "title": title[:500],
            "summary": truncate(summary),
            "image": (img if (img := _first_image(e, [description, content])) and len(img) <= 1000 else None),
            "published_at": published,
            "tags": ",".join(tags),
        })
    return items


# --- Çekme ve saklama ---

def fetch_feed(feed: Feed, timeout: float = 8.0) -> list[dict]:
    resp = httpx.get(feed.url, timeout=httpx.Timeout(timeout, connect=5.0),
                     follow_redirects=True, headers={"User-Agent": USER_AGENT})
    resp.raise_for_status()
    return parse_feed(resp.content, feed)


def store(session: Session, items: list[dict], now: dt.datetime) -> int:
    """Yeni haberleri ekler, var olanların başlık/özet/fotoğrafını günceller."""
    cutoff = now - dt.timedelta(days=KEEP_DAYS)
    items = [i for i in items if i["published_at"] >= cutoff]  # bazı akışlar aylar önceki haberleri de verir
    existing = {
        n.link: n for n in session.scalars(select(NewsItem).where(NewsItem.link.in_([i["link"] for i in items])))
    }
    added = 0
    for item in items:
        row = existing.get(item["link"])
        if row is None:
            session.add(NewsItem(**item, fetched_at=now))
            existing[item["link"]] = True  # aynı turda tekrar gelirse eklenmesin
            added += 1
        elif row is not True:
            for key in ("title", "summary", "image", "tags", "category"):
                setattr(row, key, item[key])
    session.execute(delete(NewsItem).where(NewsItem.published_at < cutoff))
    session.commit()
    return added


def retag(session: Session) -> int:
    """Etiket kalıpları değişince eski haberler de güncellensin (birkaç yüz satır, ucuz)."""
    changed = 0
    for n in session.scalars(select(NewsItem)):
        tags = tag_text(f"{n.title} {n.summary}")
        default = "kripto" if n.source.startswith("gn-kripto") else "ekonomi"
        joined, kicker = ",".join(tags), kicker_for(tags, default)
        if joined != n.tags or kicker != n.category:
            n.tags, n.category = joined, kicker
            changed += 1
    session.commit()
    return changed


_refresh_lock = threading.Lock()
_last_refresh: dict[str, object] = {"at": None, "errors": {}}


def refresh(session: Session, force: bool = False, feeds: list[Feed] | None = None) -> dict:
    """Akışlar eskidiyse yeniden çek. Aynı anda tek yenileme çalışır; diğer istekler
    beklemeden veritabanındaki haberleri kullanır."""
    now = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
    last = _last_refresh["at"]
    if not force and last is not None and now - last < dt.timedelta(minutes=REFRESH_MINUTES):
        return _last_refresh
    if not _refresh_lock.acquire(blocking=False):
        return _last_refresh
    try:
        feeds = feeds or FEEDS
        errors: dict[str, str] = {}
        collected: list[dict] = []
        with ThreadPoolExecutor(max_workers=len(feeds)) as pool:
            futures = {f.key: pool.submit(fetch_feed, f) for f in feeds}
            for key, fut in futures.items():
                try:
                    collected.extend(fut.result())
                except Exception as exc:  # bir kaynağın hatası diğerlerini durdurmasın
                    errors[key] = f"{type(exc).__name__}: {exc}"[:300]
        # Aynı haber birden çok akışta olabilir: bağlantıya göre tekilleştir
        unique = {i["link"]: i for i in collected}
        store(session, list(unique.values()), now)
        retag(session)
        _last_refresh.update(at=now, errors=errors)
        return _last_refresh
    finally:
        _refresh_lock.release()


def latest(session: Session, limit: int = 60, category: str | None = None,
           code: str | None = None, with_image: bool | None = None) -> list[NewsItem]:
    query = select(NewsItem).order_by(NewsItem.published_at.desc())
    if category:
        query = query.where(NewsItem.category == category)
    if code:
        # tags "BTC,GOLD" biçiminde; kodlar birbirinin parçası olmayacak şekilde seçildi
        query = query.where(("," + NewsItem.tags + ",").contains(f",{code},"))
    if with_image is True:
        query = query.where(NewsItem.image.is_not(None))
    rows = list(session.scalars(query.limit(limit * 3 if category is None and code is None else limit)))
    return _dedupe_titles(rows)[:limit]


def _dedupe_titles(rows: list[NewsItem]) -> list[NewsItem]:
    """Aynı haber farklı kaynaklarda neredeyse aynı başlıkla çıkar; ilkini tut."""
    seen: set[str] = set()
    out = []
    for r in rows:
        key = re.sub(r"[^a-zçğıöşü0-9]", "", lower_tr(r.title))[:60]
        if key in seen:
            continue
        seen.add(key)
        out.append(r)
    return out


def to_dict(n: NewsItem) -> dict:
    return {
        "id": n.id, "source": n.source, "source_name": n.source_name, "category": n.category,
        "title": n.title, "summary": n.summary, "link": n.link, "image": n.image,
        "published_at": n.published_at, "tags": [t for t in n.tags.split(",") if t],
    }


def main() -> None:
    from .db import SessionLocal, init_db

    init_db()
    with SessionLocal() as session:
        state = refresh(session, force=True)
        total = session.query(NewsItem).count()
    print(f"Haberler yenilendi. Toplam {total} haber.")
    for key, err in state["errors"].items():
        print(f"  HATA  {key}: {err}")


if __name__ == "__main__":
    main()
