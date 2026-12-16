"""Radar analizleri: sıra dışı piyasa hareketlerinden otomatik yazılan haberler.

Her haber sadece bizim hesapladığımız rakamlardan kurulur (değişim, z skoru, tarihsel
sıra, benzer olaylardan sonra ne olduğu, aynı anda başka neler oynadı). Neden olduğu
hakkında tahmin yürütmez; nedenler gerçek haberlerde (news.py) okunur.

Bir hareket haber olur mu?
- En az "dikkat çekici" seviyede (|z| >= 2) olmalı,
- ve taze olmalı: günlük serilerde son 6 gün, haftalıkta 16, aylıkta 75 gün içinde.
  (Bağlantı sorunu yüzünden güncellenemeyen bir gösterge eski hareketini "bugün" diye sunmasın.)
"""

import datetime as dt

import pandas as pd

from . import analysis
from .indicators import CATALOG_BY_CODE, CATEGORY_LABELS
from .turkish import ablative, capitalize_tr, date_long, number, since_year

NOTABLE = {"dikkat", "sira_disi", "asiri"}
FRESH_DAYS = {"gunluk": 6, "haftalik": 16, "aylik": 75}
SIMILAR_MIN_RATIO = 0.8   # "benzer büyüklük": bu hareketin en az %80'i kadar
SPARK_POINTS = 90

# Haber dilinde ad + ekler: (ad, bulunma eki, tamlayan eki). "Bitcoin'de", "altının"...
NAMES: dict[str, tuple[str, str, str]] = {
    "SP500": ("S&P 500", "'de", "'ün"),
    "NASDAQ": ("Nasdaq", "'ta", "'ın"),
    "BIST100": ("BIST 100", "'de", "'ün"),
    "BIST100USD": ("dolar bazlı BIST 100", "'de", "'ün"),
    "DAX": ("DAX", "'ta", "'ın"),
    "NIKKEI": ("Nikkei", "'de", "'nin"),
    "SHANGHAI": ("Şanghay borsası", "nda", "nın"),
    "GOLD": ("altın", "da", "ın"),
    "SILVER": ("gümüş", "te", "ün"),
    "BRENT": ("Brent petrol", "de", "ün"),
    "COPPER": ("bakır", "da", "ın"),
    "NATGAS": ("doğal gaz", "da", "ın"),
    "DXY": ("dolar endeksi", "nde", "nin"),
    "EURUSD": ("euro/dolar paritesi", "nde", "nin"),
    "USDTRY": ("dolar/TL", "'de", "'nin"),
    "USDJPY": ("dolar/yen kuru", "nda", "nun"),
    "FEDFUNDS": ("Fed politika faizi", "nde", "nin"),
    "US2Y": ("ABD 2 yıllık tahvil faizi", "nde", "nin"),
    "US10Y": ("ABD 10 yıllık tahvil faizi", "nde", "nin"),
    "US10Y2Y": ("ABD getiri eğrisi", "nde", "nin"),
    "REAL10Y": ("ABD reel faizi", "nde", "nin"),
    "VIX": ("VIX korku endeksi", "nde", "nin"),
    "MOVE": ("MOVE tahvil oynaklığı endeksi", "nde", "nin"),
    "HYSPREAD": ("yüksek getirili tahvil farkı", "nda", "nın"),
    "FEDBS": ("Fed bilançosu", "nda", "nun"),
    "M2": ("ABD M2 para arzı", "nda", "nın"),
    "STABLES": ("stablecoin arzı", "nda", "nın"),
    "BTC": ("Bitcoin", "'de", "'in"),
    "ETH": ("Ethereum", "'da", "'un"),
    "BTCFUND": ("Bitcoin fonlama oranı", "nda", "nın"),
}

# Hangi büyük resim başlığı bu göstergeyi en iyi açıklar
PILLAR_FOR: dict[str, str] = {
    **dict.fromkeys(["USDTRY", "BIST100", "BIST100USD"], "turkiye"),
    **dict.fromkeys(["US10Y2Y"], "getiri_egrisi"),
    **dict.fromkeys(["REAL10Y", "GOLD", "SILVER"], "reel_faiz"),
    **dict.fromkeys(["FEDFUNDS", "US2Y", "US10Y"], "para_politikasi"),
    **dict.fromkeys(["BTC", "ETH", "STABLES", "BTCFUND"], "kripto_kaldirac"),
    **dict.fromkeys(["DXY", "EURUSD", "USDJPY", "COPPER", "BRENT", "NATGAS"], "dolar"),
    **dict.fromkeys(["VIX", "MOVE", "HYSPREAD", "SP500", "NASDAQ", "DAX", "NIKKEI", "SHANGHAI"], "stres"),
    **dict.fromkeys(["FEDBS", "M2"], "likidite"),
}

ADJ = {"1G": "günlük", "1H": "haftalık", "1A": "aylık"}
LEVEL_WORD = {"dikkat": "dikkat çekici", "sira_disi": "sıra dışı", "asiri": "olağanüstü"}
LEVEL_LABEL = {"normal": "Normal", "dikkat": "Dikkat çekici", "sira_disi": "Sıra dışı", "asiri": "Aşırı"}


def _name(code: str) -> tuple[str, str, str]:
    if code in NAMES:
        return NAMES[code]
    spec = CATALOG_BY_CODE.get(code)
    return (spec.name if spec else code, "'de", "'nin")


def change_text(change: float, unit: str, signed: bool = True) -> str:
    """Başlık biçimi: "−%26,7", "+25 baz puan"."""
    sign = ("+" if change > 0 else "−" if change < 0 else "") if signed else ""
    a = abs(change)
    if unit == "bp":
        return f"{sign}{number(a, 0)} baz puan"
    digits = 0 if a >= 100 else 1 if a >= 10 else 2
    return f"{sign}%{number(a, digits)}"


def amount_text(change: float, unit: str) -> str:
    """Metin içi: "yüzde 26,7", "25 baz puan"."""
    a = abs(change)
    if unit == "bp":
        return f"{number(a, 0)} baz puan"
    return f"yüzde {number(a, 0 if a >= 100 else 1 if a >= 10 else 2)}"


def value_words(value: float, unit: str) -> str:
    if unit == "usd":
        return f"{number(value)} dolar"
    if unit == "try":
        return f"{number(value)} lira"
    if unit == "jpy":
        return f"{number(value)} yen"
    if unit == "yuzde":
        return f"yüzde {number(value, 2)}"
    if unit == "milyar_usd":
        return f"{number(value, 1)} milyar dolar"
    return f"{number(value)} puan"


def _period(move: dict) -> str:
    if move["horizon"] == "1G":
        return f"{date_long(move['date'], with_year=False)} günü"
    return {"1H": "son bir haftada", "1A": "son bir ayda"}[move["horizon"]]


def _history_years(move: dict) -> float:
    if not move.get("history_start"):
        return 0.0
    return (move["date"] - move["history_start"]).days / 365.25


def lead_move(item: dict, today: dt.date) -> dict | None:
    """Göstergenin haber değeri taşıyan en sıra dışı ve taze hareketi."""
    candidates = [m for m in item["moves"] if m.get("level") in NOTABLE and m.get("z") is not None]
    peak = item.get("recent_peak")
    if peak and peak.get("level") in NOTABLE:
        candidates.append(peak)
    window = FRESH_DAYS.get(item.get("frequency") or "gunluk", 6)
    fresh = [m for m in candidates if (today - m["date"]).days <= window]
    return max(fresh, key=lambda m: abs(m["z"])) if fresh else None


def headline(code: str, move: dict) -> str:
    name, loc, _ = _name(code)
    direction = "düşüş" if move["change"] < 0 else "yükseliş"
    adj = ADJ[move["horizon"]]
    rank, start = move.get("rank"), move.get("history_start")
    if rank and start and rank <= 25 and _history_years(move) >= 3:
        nth = "" if rank == 1 else f"{rank}. "
        return capitalize_tr(f"{name}{loc} {since_year(start.year)} en sert {nth}{adj} {direction}")
    word = LEVEL_WORD.get(move["level"], "dikkat çekici")
    return capitalize_tr(f"{name}{loc} {word} {adj} {direction}: {change_text(move['change'], move['unit'])}")


def dek(code: str, move: dict) -> str:
    name, _, gen = _name(code)
    verb = "geriledi" if move["change"] < 0 else "yükseldi"
    z = abs(move["z"]) if move.get("z") is not None else None
    text = f"{capitalize_tr(name)} {_period(move)} {amount_text(move['change'], move['unit'])} {verb}."
    if z is not None:
        text += f" Hareket, {name}{gen} olağan oynaklığının {number(z, 1)} katı."
    return text


def rarity_paragraph(code: str, move: dict) -> str:
    name, _, gen = _name(code)
    direction = "düşüş" if move["change"] < 0 else "yükseliş"
    possessive = "düşüşü" if move["change"] < 0 else "yükselişi"
    adj = ADJ[move["horizon"]]
    parts = []
    if move.get("z") is not None:
        parts.append(
            f"Bu hareket, {name}{gen} son dönemdeki olağan oynaklığının yaklaşık {number(abs(move['z']), 1)} "
            f"katı büyüklüğünde; Radar ölçeğinde “{LEVEL_LABEL.get(move['level'], '')}” sınıfında."
        )
    start = move.get("history_start")
    if start and move.get("rank"):
        if move["count_all"] == 0:
            parts.append(f"Verinin başladığı {start.year}{ablative(start.year)} bu yana bundan sert bir {adj} "
                         f"{direction} yaşanmadı.")
        else:
            parts.append(f"{since_year(start.year)} bundan daha sert {number(move['count_all'], 0)} {adj} "
                         f"{direction} yaşandı.")
        if move.get("last_seen") and move.get("last_seen_change") is not None:
            parts.append(f"Bundan büyüğü en son {date_long(move['last_seen'])} tarihinde görülmüştü "
                         f"({change_text(move['last_seen_change'], move['unit'])}).")
        years = move.get("recent_years", analysis.RECENT_YEARS)
        if _history_years(move) > years + 1:
            if move["count_recent"] == 0:
                parts.append(f"Son {years} yılın en sert {adj} {possessive} oldu.")
            else:
                parts.append(f"Son {years} yılda bundan sert {move['count_recent']} {adj} {direction} görüldü.")
    return " ".join(parts)


def similar_history(values: pd.Series, move: dict, forward_days: int = analysis.FORWARD_DAYS) -> dict | None:
    """Tarihteki benzer büyüklükteki hareketler ve her birinden sonraki 30 gün."""
    horizon = analysis.HORIZON_BY_CODE[move["horizon"]]
    unit = move["unit"]
    changes = analysis.compute_changes(values, horizon, unit)
    at = pd.Timestamp(move["date"])
    gap = max(horizon.days or 0, 7)
    threshold = abs(move["change"]) * SIMILAR_MIN_RATIO
    same = changes[(changes.index < at - pd.Timedelta(days=gap)) & (changes.abs() >= threshold)]
    same = same[same < 0] if move["change"] < 0 else same[same > 0]
    if same.empty:
        return None
    episodes = analysis.decluster(same, gap)
    rows = []
    for ts, change in episodes.items():
        after = analysis.forward_change(values, ts, forward_days, unit)
        if after is not None:
            rows.append({"date": ts.date(), "change": float(change), "after_change": after})
    if len(rows) < 3:
        return None
    afters = [r["after_change"] for r in rows]
    rows.sort(key=lambda r: r["date"], reverse=True)
    return {
        "count": len(rows),
        "up": sum(1 for a in afters if a > 0),
        "down": sum(1 for a in afters if a < 0),
        "median_after": float(pd.Series(afters).median()),
        "forward_days": forward_days,
        "unit": unit,
        "items": rows[:10],
    }


def similar_paragraph(code: str, move: dict, similar: dict | None) -> str | None:
    if not similar:
        return None
    direction = "düşüş" if move["change"] < 0 else "yükseliş"
    adj = ADJ[move["horizon"]]
    start = move.get("history_start")
    since = f"{since_year(start.year)} " if start else ""
    return (
        f"Geçmişe bakınca: {since}bu büyüklükte {similar['count']} {adj} {direction} yaşanmış. "
        f"Bunların {similar['up']} tanesinin ardından sonraki {similar['forward_days']} günde yükseliş, "
        f"{similar['down']} tanesinin ardından düşüş geldi; ortanca değişim "
        f"{change_text(similar['median_after'], similar['unit'])}. Geçmiş, geleceğin garantisi değildir."
    )


def co_movers(code: str, move: dict, items: list[dict], today: dt.date, limit: int = 3) -> list[dict]:
    """Aynı dönemde (aynı ufukta) belirgin hareket eden diğer göstergeler."""
    out = []
    for item in items:
        if item["code"] == code or not item.get("last_date"):
            continue
        if (today - item["last_date"]).days > FRESH_DAYS.get(item.get("frequency") or "gunluk", 6):
            continue
        m = next((m for m in item["moves"] if m["horizon"] == move["horizon"]), None)
        if m and m.get("z") is not None and abs(m["z"]) >= 1.5:
            out.append({"code": item["code"], "name": capitalize_tr(_name(item["code"])[0]),
                        "change": m["change"], "unit": m["unit"],
                        "z": m["z"], "horizon": m["horizon"]})
    out.sort(key=lambda x: abs(x["z"]), reverse=True)
    return out[:limit]


def co_movers_paragraph(movers: list[dict], move: dict) -> str:
    if not movers:
        return "Diğer piyasalarda aynı dönemde benzer ölçekte bir hareket görülmedi; hareket piyasa geneline yayılmadı."
    parts = [f"{m['name']} ({change_text(m['change'], m['unit'])})" for m in movers]
    return f"Aynı dönemde öne çıkan diğer {ADJ[move['horizon']]} hareketler: " + ", ".join(parts) + "."


def build_story(item: dict, values: pd.Series, move: dict, items: list[dict], pillars: dict[str, dict],
                today: dt.date) -> dict:
    code = item["code"]
    name, _, _ = _name(code)
    at = pd.Timestamp(move["date"])
    value_then = float(values.asof(at)) if not values.empty else item.get("last_value")
    verb = "geriledi" if move["change"] < 0 else "yükseldi"
    arrive = "indi" if move["change"] < 0 else "çıktı"
    similar = similar_history(values, move)
    movers = co_movers(code, move, items, today)
    pillar = pillars.get(PILLAR_FOR.get(code, ""))

    # Giriş paragrafı: ne oldu + ne kadar nadir (gazetelerdeki "spot + bağlam" girişi)
    lead = (f"{capitalize_tr(name)} {_period(move)} {amount_text(move['change'], move['unit'])} {verb} ve "
            f"{value_words(value_then, item['unit'])} seviyesine {arrive}.")
    body = [f"{lead} {rarity_paragraph(code, move)}".strip()]
    if (p := similar_paragraph(code, move, similar)):
        body.append(p)
    body.append(co_movers_paragraph(movers, move))
    if pillar:
        body.append(f"Büyük resim ({pillar['title']}): {pillar['status']}. {pillar['summary']}")

    facts = [
        {"label": "Değer", "value": value_words(value_then, item["unit"])},
        {"label": f"Değişim ({ADJ[move['horizon']]})", "value": change_text(move["change"], move["unit"])},
    ]
    if move.get("z") is not None:
        facts.append({"label": "Sıra dışılık", "value": f"{number(abs(move['z']), 1)}σ"})
    if move.get("rank") and move.get("history_start"):
        facts.append({"label": f"{move['history_start'].year}{ablative(move['history_start'].year)} bu yana sıra",
                      "value": f"{number(move['rank'], 0)}."})
    if similar:
        facts.append({"label": f"Benzerlerinden sonra {similar['forward_days']} gün (ortanca)",
                      "value": change_text(similar["median_after"], similar["unit"])})

    related = [m["code"] for m in movers]
    if pillar:
        related += [c for c in pillar["codes"] if c != code]
    spark = values.iloc[-SPARK_POINTS:]
    category = item["category"]
    return {
        "slug": code.lower(),
        "code": code,
        "name": item["name"],
        "category": category,
        "kicker": CATEGORY_LABELS.get(category, category),
        "headline": headline(code, move),
        "dek": dek(code, move),
        "date": move["date"],
        "level": move["level"],
        "z": move["z"],
        "horizon": move["horizon"],
        "change": move["change"],
        "unit": move["unit"],
        "value": value_then,
        "value_unit": item["unit"],
        "body": [p for p in body if p],
        "facts": facts,
        "similar": similar,
        "co_movers": movers,
        "related": list(dict.fromkeys(related))[:6],
        "pillar": pillar,
        "spark": [[ts.date(), float(v)] for ts, v in spark.items()],
    }


def build_all(items: list[dict], series: dict[str, pd.Series], big_picture: dict,
              today: dt.date | None = None) -> list[dict]:
    """Haber değeri taşıyan tüm hareketler, en sıra dışıdan başlayarak."""
    today = today or dt.date.today()
    pillars = {p["key"]: p for p in big_picture.get("pillars", [])}
    stories = []
    for item in items:
        move = lead_move(item, today)
        if move is None or item["code"] not in series:
            continue
        stories.append(build_story(item, series[item["code"]], move, items, pillars, today))
    stories.sort(key=lambda s: abs(s["z"] or 0), reverse=True)
    return stories
