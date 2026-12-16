"""Büyük resim: piyasanın "havası" tek bakışta.

Günlük hareketler gürültülüdür; asıl yönü belirleyen birkaç yapısal etken vardır:
para politikası, getiri eğrisi, likidite, dolar, stres, reel faiz. Her başlık birkaç
göstergeden basit ve açıklanabilir kurallarla bir duruma çevrilir.

Ton (tone), riskli varlıklar (hisse, kripto) açısından yorumdur:
  olumlu = rüzgâr arkadan, olumsuz = rüzgâr önden, notr = belirgin değil.
Kurallar bilinçli olarak basit tutuldu: her eşiğin neden orada olduğu açıklanabilmeli.
"""

from collections.abc import Callable

import pandas as pd

TONES = ("olumlu", "notr", "olumsuz")


def _last(s: pd.Series | None) -> float | None:
    return float(s.iloc[-1]) if s is not None and len(s) else None


def _value_days_ago(s: pd.Series, days: int) -> float | None:
    if s is None or s.empty:
        return None
    target = s.index[-1] - pd.Timedelta(days=days)
    if target < s.index[0]:
        return None
    return float(s.asof(target))


def _pct_change(s: pd.Series | None, days: int) -> float | None:
    old = _value_days_ago(s, days)
    if old in (None, 0):
        return None
    return (float(s.iloc[-1]) / old - 1) * 100


def _bp_change(s: pd.Series | None, days: int) -> float | None:
    old = _value_days_ago(s, days)
    return None if old is None else (float(s.iloc[-1]) - old) * 100


def _percentile(s: pd.Series | None, years: int = 10) -> float | None:
    """Son değer, son `years` yılın yüzde kaçından yüksek."""
    if s is None or len(s) < 30:
        return None
    window = s[s.index >= s.index[-1] - pd.DateOffset(years=years)]
    return float((window < window.iloc[-1]).mean() * 100)


def _fmt(x: float | None, suffix: str = "", digits: int = 2, sign: bool = False) -> str:
    if x is None:
        return "—"
    text = f"{x:+.{digits}f}" if sign else f"{x:.{digits}f}"
    return text.replace(".", ",") + suffix


def _pillar(key, title, status, tone, summary, facts, codes) -> dict:
    return {"key": key, "title": title, "status": status, "tone": tone,
            "summary": summary, "facts": facts, "codes": codes}


# --- Başlıklar ---

def monetary_policy(s: dict[str, pd.Series]) -> dict | None:
    fed, us2y = _last(s.get("FEDFUNDS")), _last(s.get("US2Y"))
    if fed is None or us2y is None:
        return None
    gap = us2y - fed  # 2 yıllık faiz, önümüzdeki ~2 yılın beklenen politika faizini yansıtır
    if gap <= -0.5:
        status, tone = "Piyasa faiz indirimi bekliyor", "olumlu"
    elif gap >= 0.25:
        status, tone = "Piyasa faiz artırımı bekliyor", "olumsuz"
    else:
        status, tone = "Piyasa faizlerin sabit kalmasını bekliyor", "notr"
    return _pillar(
        "para_politikasi", "Para politikası", status, tone,
        "ABD 2 yıllık tahvil faizi, piyasanın önümüzdeki iki yıl için beklediği Fed faizini yansıtır. "
        "Fed faizinin altındaysa piyasa indirim, üstündeyse artırım bekliyor demektir.",
        [{"label": "Fed politika faizi", "value": _fmt(fed, "%")},
         {"label": "ABD 2Y faiz", "value": _fmt(us2y, "%")},
         {"label": "Fark (2Y − Fed)", "value": _fmt(gap * 100, " bp", 0, sign=True)},
         {"label": "2Y faizin 3 aylık değişimi", "value": _fmt(_bp_change(s.get("US2Y"), 90), " bp", 0, sign=True)}],
        ["FEDFUNDS", "US2Y"],
    )


def yield_curve(s: dict[str, pd.Series]) -> dict | None:
    curve = s.get("US10Y2Y")
    level = _last(curve)
    if level is None:
        return None
    recent = curve[curve.index >= curve.index[-1] - pd.Timedelta(days=730)]
    was_inverted = bool((recent < 0).any())
    if level < 0:
        status, tone = "Ters eğri: resesyon sinyali", "olumsuz"
    elif was_inverted:
        status, tone = "Ters eğri yakın zamanda düzeldi", "olumsuz"
    elif level < 0.5:
        status, tone = "Düz eğri", "notr"
    else:
        status, tone = "Normal (pozitif) eğri", "olumlu"
    return _pillar(
        "getiri_egrisi", "Getiri eğrisi", status, tone,
        "Normalde uzun vadeli faiz kısa vadeliden yüksektir. Ters dönmesi (10Y < 2Y) 1970'lerden beri "
        "çoğu ABD resesyonundan önce görüldü. Resesyon çoğu zaman eğri ters iken değil, yeniden düzelirken geldi.",
        [{"label": "10Y − 2Y", "value": _fmt(level * 100, " bp", 0, sign=True)},
         {"label": "Son 2 yılda ters döndü mü", "value": "Evet" if was_inverted else "Hayır"}],
        ["US10Y2Y", "US10Y", "US2Y"],
    )


def liquidity(s: dict[str, pd.Series]) -> dict | None:
    fed_bs = _pct_change(s.get("FEDBS"), 91)
    m2 = _pct_change(s.get("M2"), 365)
    stables = _pct_change(s.get("STABLES"), 90)
    signals = [x for x in (fed_bs, m2, stables) if x is not None]
    if not signals:
        return None
    positive = sum(1 for x in (fed_bs, m2, stables) if x is not None and x > 1)
    negative = sum(1 for x in (fed_bs, m2, stables) if x is not None and x < -1)
    if positive >= 2 and negative == 0:
        status, tone = "Likidite artıyor", "olumlu"
    elif negative >= 2 or (negative >= 1 and positive == 0):
        status, tone = "Likidite daralıyor", "olumsuz"
    else:
        status, tone = "Karışık sinyaller", "notr"
    return _pillar(
        "likidite", "Likidite", status, tone,
        "Piyasadaki para miktarı. Fed bilançosu büyürken (QE) ve para arzı artarken riskli varlıklar "
        "genelde desteklenir. Kripto en duyarlı varlık sınıfıdır. Stablecoin arzı kriptoya girmeye hazır parayı gösterir.",
        [{"label": "Fed bilançosu (3 ay)", "value": _fmt(fed_bs, "%", 1, sign=True)},
         {"label": "M2 para arzı (1 yıl)", "value": _fmt(m2, "%", 1, sign=True)},
         {"label": "Stablecoin arzı (3 ay)", "value": _fmt(stables, "%", 1, sign=True)}],
        ["FEDBS", "M2", "STABLES"],
    )


def dollar(s: dict[str, pd.Series]) -> dict | None:
    dxy = s.get("DXY")
    level = _last(dxy)
    if level is None or len(dxy) < 200:
        return None
    ma200 = float(dxy.iloc[-200:].mean())
    diff = (level / ma200 - 1) * 100
    if diff >= 2:
        status, tone = "Dolar güçleniyor", "olumsuz"
    elif diff <= -2:
        status, tone = "Dolar zayıflıyor", "olumlu"
    else:
        status, tone = "Dolar yatay", "notr"
    return _pillar(
        "dolar", "Dolar", status, tone,
        "Güçlü dolar küresel finansal koşulları sıkılaştırır: dolar borcu olan ülkeler, gelişmekte olan "
        "piyasalar, emtia ve kripto genelde baskı görür. 200 günlük ortalama uzun vadeli yönü gösterir.",
        [{"label": "DXY", "value": _fmt(level)},
         {"label": "200 günlük ortalamaya göre", "value": _fmt(diff, "%", 1, sign=True)},
         {"label": "3 aylık değişim", "value": _fmt(_pct_change(dxy, 90), "%", 1, sign=True)}],
        ["DXY", "EURUSD"],
    )


def stress(s: dict[str, pd.Series]) -> dict | None:
    vix, hy = _last(s.get("VIX")), _last(s.get("HYSPREAD"))
    if vix is None:
        return None
    hy_series = s.get("HYSPREAD")
    hy_pct = _percentile(hy_series)
    # FRED bu seriyi lisans nedeniyle sadece son ~3 yıl için veriyor; etikette gerçek dönemi göster
    hy_years = (
        max(1, round((hy_series.index[-1] - hy_series.index[0]).days / 365))
        if hy_series is not None and len(hy_series) else 0
    )
    hy_years = min(hy_years, 10)
    # Mutlak eşikler: HY farkının uzun vadeli ortalaması ~%4,5-5; 2008'de ~%20, 2020'de ~%11'e
    # çıktı. (FRED seriyi sadece son ~3 yıl verdiği için yüzdelik dilim tek başına yanıltıcı.)
    vix_level = 0 if vix < 16 else 1 if vix < 22 else 2 if vix < 30 else 3
    hy_level = 0 if hy is None else 0 if hy < 4 else 1 if hy < 5.5 else 2 if hy < 7.5 else 3
    level = max(vix_level, hy_level)
    status, tone = [("Sakin", "olumlu"), ("Normal", "notr"), ("Gergin", "olumsuz"), ("Yüksek stres", "olumsuz")][level]
    return _pillar(
        "stres", "Stres ve korku", status, tone,
        "VIX hisse piyasasının beklenen oynaklığıdır: 16 altı sakin, 22-30 gergin, 30 üstü panik. "
        "Yüksek getirili tahvil farkı riskli şirketlerin borçlanma maliyetidir. Bu fark açılıyorsa "
        "sorun hisse piyasasından kredi piyasasına sıçramış demektir. %4 altı rahat, %5,5 üstü gergin, "
        "%7,5 üstü stres.",
        [{"label": "VIX", "value": _fmt(vix, digits=1)},
         {"label": "Yüksek getirili tahvil farkı", "value": _fmt(hy, "%")},
         {"label": f"Bu fark son {hy_years} yılın", "value": f"%{hy_pct:.0f}'inden yüksek" if hy_pct is not None else "—"},
         {"label": "MOVE (tahvil oynaklığı)", "value": _fmt(_last(s.get("MOVE")), digits=0)}],
        ["VIX", "HYSPREAD", "MOVE"],
    )


def real_rates(s: dict[str, pd.Series]) -> dict | None:
    real = _last(s.get("REAL10Y"))
    if real is None:
        return None
    if real >= 2:
        status, tone = "Yüksek reel faiz", "olumsuz"
    elif real <= 0.5:
        status, tone = "Düşük reel faiz", "olumlu"
    else:
        status, tone = "Orta seviye reel faiz", "notr"
    return _pillar(
        "reel_faiz", "Reel faiz", status, tone,
        "Enflasyondan arındırılmış faiz, paranın gerçek maliyetidir. Yüksekken faiz getirmeyen varlıklar "
        "(altın, kripto) ve kârı uzak gelecekte olan büyüme hisseleri baskı görür.",
        [{"label": "ABD 10Y reel faiz", "value": _fmt(real, "%")},
         {"label": "3 aylık değişim", "value": _fmt(_bp_change(s.get("REAL10Y"), 90), " bp", 0, sign=True)}],
        ["REAL10Y", "GOLD"],
    )


def turkey(s: dict[str, pd.Series]) -> dict | None:
    usdtry = s.get("USDTRY")
    if usdtry is None or usdtry.empty:
        return None
    try_month = _pct_change(usdtry, 30)
    try_year = _pct_change(usdtry, 365)
    bist_usd = _pct_change(s.get("BIST100USD"), 90)
    if try_month is not None and try_month >= 4:
        status, tone = "TL'de sert değer kaybı", "olumsuz"
    elif try_month is not None and try_month <= 1.5:
        status, tone = "TL'de kontrollü seyir", "notr"
    else:
        status, tone = "TL'de belirgin değer kaybı", "notr"
    return _pillar(
        "turkiye", "Türkiye", status, tone,
        "Dolar/TL'nin aylık değişimi kurdaki baskıyı gösterir. Dolar bazlı BIST 100 ise TL'deki değer "
        "kaybını ayıklar ve yabancı yatırımcının gerçekte ne kazandığını gösterir.",
        [{"label": "USD/TRY", "value": _fmt(_last(usdtry), digits=2)},
         {"label": "USD/TRY (1 ay)", "value": _fmt(try_month, "%", 1, sign=True)},
         {"label": "USD/TRY (1 yıl)", "value": _fmt(try_year, "%", 1, sign=True)},
         {"label": "BIST 100 dolar bazlı (3 ay)", "value": _fmt(bist_usd, "%", 1, sign=True)}],
        ["USDTRY", "BIST100USD", "BIST100"],
    )


def crypto_leverage(s: dict[str, pd.Series]) -> dict | None:
    funding = s.get("BTCFUND")
    if funding is None or len(funding) < 7:
        return None
    avg7 = float(funding.iloc[-7:].mean())
    if avg7 >= 20:
        status, tone = "Aşırı kaldıraç (long ağırlıklı)", "olumsuz"
    elif avg7 < 0:
        status, tone = "Short ağırlıklı, korku hâkim", "notr"
    else:
        status, tone = "Kaldıraç normal", "notr"
    return _pillar(
        "kripto_kaldirac", "Kripto kaldıracı", status, tone,
        "Fonlama oranı, vadeli işlemlerde yükselişe oynayanların (long) düşüşe oynayanlara (short) ödediği ücrettir. "
        "Çok yüksekse piyasa kaldıraçla şişmiş demektir. Ani bir düşüşte zincirleme tasfiyeler (likidasyon) "
        "düşüşü büyütür. Kripto çöküşlerinin çoğu böyle büyür.",
        [{"label": "BTC fonlama (7 gün ort., yıllık)", "value": _fmt(avg7, "%", 1)},
         {"label": "Son gün", "value": _fmt(_last(funding), "%", 1)},
         {"label": "BTC (1 hafta)", "value": _fmt(_pct_change(s.get("BTC"), 7), "%", 1, sign=True)}],
        ["BTCFUND", "BTC", "STABLES"],
    )


PILLARS: list[Callable[[dict[str, pd.Series]], dict | None]] = [
    monetary_policy, yield_curve, liquidity, dollar, stress, real_rates, turkey, crypto_leverage,
]


def build(series: dict[str, pd.Series]) -> dict:
    pillars = [p for f in PILLARS if (p := f(series)) is not None]
    counts = {t: sum(1 for p in pillars if p["tone"] == t) for t in TONES}
    if counts["olumlu"] >= counts["olumsuz"] + 2:
        overall = "Riskli varlıklar için ortam destekleyici"
    elif counts["olumsuz"] >= counts["olumlu"] + 2:
        overall = "Riskli varlıklar için ortam zorlu"
    else:
        overall = "Karışık ortam"
    return {"overall": overall, "counts": counts, "pillars": pillars}
