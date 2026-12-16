import datetime as dt

import numpy as np
import pandas as pd
import pytest

from app import analysis, news, stories, turkish
from app.models import NewsItem

# --- Türkçe ekler ---


@pytest.mark.parametrize("year, suffix", [
    (2017, "'den"), (2019, "'dan"), (2003, "'ten"), (2005, "'ten"), (2010, "'dan"), (2000, "'den"),
    (1987, "'den"), (2006, "'dan"), (1960, "'tan"), (1940, "'tan"), (1990, "'dan"), (2020, "'den"),
    (1928, "'den"), (2100, "'den"),
])
def test_ablative_follows_vowel_harmony(year, suffix):
    assert turkish.ablative(year) == suffix


def test_turkish_case_and_numbers():
    assert turkish.lower_tr("IĞDIR İSTANBUL") == "ığdır istanbul"
    assert turkish.capitalize_tr("istanbul") == "İstanbul"
    assert turkish.number(43533.2) == "43.533"
    assert turkish.number(-1.234) == "−1,23"
    assert turkish.date_long(dt.date(2026, 12, 4)) == "4 Aralık 2026"


# --- Haber etiketleme ---


@pytest.mark.parametrize("text, tags", [
    ("Bitcoin'de sert düşüş, altın rekor kırdı", ["BTC", "GOLD"]),
    ("Fiyatlar beklentilerin altında kaldı", []),
    ("Şirket 13 milyar dolarlık yatırım yapacak", []),
    ("Avrupa'dan altın ödül aldı", []),
    ("Borsa güne yükselişle başladı", ["BIST100"]),
    ("Fed faizi sabit tuttu", ["FEDFUNDS"]),
    ("Fed'in kararı sonrası dolar/TL yükseldi", ["FEDFUNDS", "USDTRY"]),
    ("Federasyon başkanı açıklama yaptı", []),
    ("LME'de borsada tarihi bir arz sıkışıklığı", []),
    ("Çin'in 10 yıllık tahvil faizi geriledi", []),
    ("Türkiye'nin ABD tahvili portföyü küçüldü", ["US10Y"]),
    ("Borsa İstanbul'da BIST 100 rekor kırdı", ["BIST100"]),
    ("Kripto para piyasasında satış dalgası", ["BTC"]),
])
def test_tag_text(text, tags):
    assert news.tag_text(text) == tags


FEED = news.Feed("test", "Test Haber", "https://example.com/rss")

RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:media="http://search.yahoo.com/mrss/"><channel>
<item><title><![CDATA[Bitcoin 90 bin doları aştı]]></title>
<link>https://example.com/a</link><pubDate>Wed, 16 Dec 2026 11:57:47 GMT</pubDate>
<description><![CDATA[<p>Kripto piyasasında <b>yükseliş</b> &amp; iyimserlik.</p>]]></description>
<media:content url="https://img.example.com/a.jpg" type="image/jpeg" medium="image"/></item>
<item><title>Tarihsiz haber</title><link>https://example.com/b</link></item>
<item><title>Görselsiz haber</title><link>https://example.com/c</link>
<pubDate>Wed, 16 Dec 2026 14:00:00 +0300</pubDate>
<description><![CDATA[<img src="https://img.example.com/c.jpg"/>Metin]]></description></item>
</channel></rss>"""

ATOM = """<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
<entry><title type="text">Altın fiyatları yükseldi</title>
<link rel="alternate" href="https://example.com/atom1"/>
<published>2026-12-16T10:00:00+03:00</published>
<summary type="text">Ons altın 4 bin doları aştı.</summary>
<content type="html"><![CDATA[<img src="https://img.example.com/atom.jpg"/><p>Detay</p>]]></content></entry>
</feed>"""


def test_parse_rss():
    items = news.parse_feed(RSS, FEED)
    assert [i["link"] for i in items] == ["https://example.com/a", "https://example.com/c"]  # tarihsiz atlandı
    a, c = items
    assert a["title"] == "Bitcoin 90 bin doları aştı"
    assert a["summary"] == "Kripto piyasasında yükseliş & iyimserlik."
    assert a["image"] == "https://img.example.com/a.jpg"
    assert a["tags"] == "BTC" and a["category"] == "kripto"
    assert a["published_at"] == dt.datetime(2026, 12, 16, 11, 57, 47)
    assert c["image"] == "https://img.example.com/c.jpg"
    assert c["published_at"] == dt.datetime(2026, 12, 16, 11, 0)  # UTC'ye çevrildi


def test_parse_atom():
    [item] = news.parse_feed(ATOM, FEED)
    assert item["link"] == "https://example.com/atom1"
    assert item["image"] == "https://img.example.com/atom.jpg"
    assert item["tags"] == "GOLD" and item["category"] == "emtia"


def test_google_news_title_suffix_and_source():
    xml = """<rss><channel><item><title>Bitcoin düşüyor - Örnek Gazete</title>
    <link>https://news.google.com/x</link><pubDate>Wed, 16 Dec 2026 09:13:32 GMT</pubDate>
    <description>&lt;a href="x"&gt;Bitcoin düşüyor&lt;/a&gt;</description>
    <source url="https://ornek.com">Örnek Gazete</source></item></channel></rss>"""
    [item] = news.parse_feed(xml, news.Feed("gn-test", "Google Haberler", "https://x", "kripto"))
    assert item["title"] == "Bitcoin düşüyor"
    assert item["source_name"] == "Örnek Gazete"
    assert item["summary"] == ""


def test_entity_declarations_are_rejected():
    evil = '<?xml version="1.0"?><!DOCTYPE r [<!ENTITY a "aaaa">]><rss><channel></channel></rss>'
    with pytest.raises(ValueError):
        news.parse_feed(evil, FEED)


def test_store_dedupes_and_drops_old(session):
    now = dt.datetime(2026, 12, 16, 12)
    items = news.parse_feed(RSS, FEED)
    old = {**items[0], "link": "https://example.com/old", "published_at": now - dt.timedelta(days=30)}
    assert news.store(session, items + [old], now) == 2
    assert news.store(session, items, now) == 0  # ikinci kez eklenmez
    assert session.query(NewsItem).count() == 2
    assert [n.link for n in news.latest(session, code="BTC")] == ["https://example.com/a"]


# --- Radar analizleri ---


def _series_with_crash(days=1500, crash=-0.25):
    rng = np.random.default_rng(7)
    idx = pd.date_range("2022-01-01", periods=days, freq="D")
    values = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, days)))
    values[-1] = values[-2] * (1 + crash)
    return pd.Series(values, index=idx)


def _item(code, values, category="kripto", unit="usd"):
    result = analysis.analyze_indicator(values, "%", "gunluk")
    return {"code": code, "name": code, "category": category, "unit": unit, "frequency": "gunluk",
            "last_date": values.index[-1].date(), "last_value": float(values.iloc[-1]), **result}


def test_story_is_written_for_extreme_fresh_move():
    values = _series_with_crash()
    item = _item("BTC", values)
    today = values.index[-1].date()
    [story] = stories.build_all([item], {"BTC": values}, {"pillars": []}, today=today)
    assert story["headline"].startswith("Bitcoin'de ")
    assert "düşüş" in story["headline"]
    assert story["level"] == "asiri"
    assert story["body"][0].startswith("Bitcoin ")
    assert "yüzde 25" in story["body"][0]
    assert len(story["spark"]) == stories.SPARK_POINTS


def test_stale_moves_are_not_news():
    values = _series_with_crash()
    item = _item("BTC", values)
    later = values.index[-1].date() + dt.timedelta(days=30)
    assert stories.build_all([item], {"BTC": values}, {"pillars": []}, today=later) == []


def test_calm_market_has_no_stories():
    values = _series_with_crash(crash=0.0)
    item = _item("BTC", values)
    assert stories.build_all([item], {"BTC": values}, {"pillars": []}, today=values.index[-1].date()) == []
