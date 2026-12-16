"""Analiz: bir hareket ne kadar büyük, ne kadar nadir?

Üç kavram:

1. DEĞİŞİM: Fiyatlarda yüzde (%), faizlerde baz puan (bp; 0,01 yüzde puan).
   %5,00 -> %5,10 faiz "+%2" değil "+10 bp"dir.

2. SIRA DIŞILIK SKORU (z): Hareketin, o göstergenin son dönemdeki tipik
   oynaklığına (standart sapma) oranı. Bitcoin'de %5 sıradan, S&P 500'de %5
   tarihi; z ikisini aynı ölçeğe getirir. Oynaklık hesaplanırken incelenen
   hareketin kendisi dışarıda bırakılır, yoksa büyük hareket kendi ölçüsünü şişirir.

3. NADİRLİK: "Tarihte bundan büyük kaç hareket oldu?" Aynı yönde, en az bu
   büyüklükte geçmiş hareketler sayılır. Haftalık/aylık değişimlerde ardışık
   günlerin pencereleri üst üste biner (bir çöküş haftası 5 ayrı "büyük hafta"
   gibi görünür). Bu yüzden birbirine pencere uzunluğundan yakın hareketler tek
   OLAY sayılır (declustering), en büyüğü temsilci olur.

Zaman ufukları takvim günüyle tanımlanır: "1 hafta" = 7 takvim günü önceki son
değer. Böylece 7/24 işlem gören kripto ile hafta içi işlem gören borsalar
aynı anlamda kıyaslanır.
"""

import bisect
from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class Horizon:
    code: str
    label: str
    days: int | None     # None = bir önceki gözlem (günlük değişim)
    sigma_window_days: int  # oynaklığın hesaplandığı geçmiş pencere


HORIZONS: list[Horizon] = [
    Horizon("1G", "1 gün", None, 365),
    Horizon("1H", "1 hafta", 7, 730),
    Horizon("1A", "1 ay", 30, 1095),
]
HORIZON_BY_CODE = {h.code: h for h in HORIZONS}

# Haftalık/aylık açıklanan serilerde "1 günlük değişim" anlamsız: bir önceki gözlem
# bir hafta/ay öncesidir. Bu serilerde sadece anlamlı ufuklar hesaplanır.
HORIZONS_BY_FREQUENCY = {
    "gunluk": ["1G", "1H", "1A"],
    "haftalik": ["1H", "1A"],
    "aylik": ["1A"],
}

RECENT_YEARS = 10
MIN_SIGMA_OBS = 30
FORWARD_DAYS = 30
RECENT_PEAK_DAYS = 7
RECENT_PEAK_MIN_Z = 3.0

# |z| eşikleri -> seviye
LEVELS = [(5.0, "asiri"), (3.0, "sira_disi"), (2.0, "dikkat"), (0.0, "normal")]


def change_unit(unit: str) -> str:
    """Birimi yüzde olan göstergelerde (faizler, farklar) değişim baz puandır."""
    return "bp" if unit == "yuzde" else "%"


def level_for(z: float | None) -> str | None:
    if z is None:
        return None
    for threshold, name in LEVELS:
        if abs(z) >= threshold:
            return name
    return "normal"


def to_series(rows) -> pd.Series:
    """[(tarih, değer), ...] -> tarih indeksli, sıralı, tekil pandas serisi."""
    if not rows:
        return pd.Series(dtype=float)
    s = pd.Series(
        [float(v) for _, v in rows],
        index=pd.DatetimeIndex([pd.Timestamp(d) for d, _ in rows]),
        dtype=float,
    )
    return s[~s.index.duplicated(keep="last")].sort_index()


def _value_days_ago(values: pd.Series, days: int) -> pd.Series:
    """Her tarih için, `days` takvim günü önceki (ya da ondan önceki son) değer."""
    shifted = values.reindex(values.index - pd.Timedelta(days=days), method="ffill")
    return pd.Series(shifted.to_numpy(), index=values.index)


def compute_changes(values: pd.Series, horizon: Horizon, unit: str) -> pd.Series:
    base = values.shift(1) if horizon.days is None else _value_days_ago(values, horizon.days)
    if unit == "bp":
        changes = (values - base) * 100
    else:
        changes = (values / base - 1) * 100
    # Yuvarlama: 5.08-5.07 = 1.0000000000000009 bp gibi kayan nokta artıkları
    # "eşit büyüklükte" hareketlerin sayımını bozmasın.
    return changes.replace([np.inf, -np.inf], np.nan).dropna().round(8)


def _exclusion_cutoff(at: pd.Timestamp, horizon: Horizon) -> pd.Timestamp:
    """Bu tarihten SONRAKİ hareketler incelenen hareketle aynı pencereyi paylaşır."""
    return at - pd.Timedelta(days=horizon.days or 0)


def _history_before(changes: pd.Series, at: pd.Timestamp, horizon: Horizon) -> pd.Series:
    cutoff = _exclusion_cutoff(at, horizon)
    hist = changes[changes.index <= cutoff]
    if horizon.days is None:
        hist = hist[hist.index < at]
    return hist


def sigma_at(changes: pd.Series, at: pd.Timestamp, horizon: Horizon) -> float | None:
    """`at` tarihindeki hareketi hariç tutarak, önceki pencerenin standart sapması."""
    hist = _history_before(changes, at, horizon)
    end = hist.index[-1] if len(hist) else at
    window = hist[hist.index > end - pd.Timedelta(days=horizon.sigma_window_days)]
    if len(window) < MIN_SIGMA_OBS:
        return None
    sigma = float(window.std())
    return sigma if sigma > 0 else None


def decluster(changes: pd.Series, min_gap_days: int, limit: int | None = None) -> pd.Series:
    """Büyükten küçüğe sırala; daha önce seçilmiş bir olaya `min_gap_days`ten yakın olanları at.

    Sonuç büyüklük sırasındadır. min_gap_days=0 ise hiçbir şey birleştirilmez.
    """
    if changes.empty:
        return changes
    order = changes.abs().sort_values(ascending=False, kind="stable").index
    if min_gap_days <= 0:
        picked_idx = order if limit is None else order[:limit]
        return changes[picked_idx]

    ordinals = (order - pd.Timestamp("1970-01-01")).days.to_numpy()
    picked: list[int] = []
    keep = []
    for idx, day in zip(order, ordinals):
        i = bisect.bisect_left(picked, day - min_gap_days + 1)
        if i < len(picked) and picked[i] < day + min_gap_days:
            continue  # seçili bir olayın penceresinde
        bisect.insort(picked, day)
        keep.append(idx)
        if limit is not None and len(keep) >= limit:
            break
    return changes[keep]


def rarity(changes: pd.Series, at: pd.Timestamp, horizon: Horizon) -> dict:
    """`at` tarihindeki hareketin tarihsel nadirliği."""
    value = float(changes.loc[at])
    hist = _history_before(changes, at, horizon)
    empty = {
        "rank": None, "count_all": 0, "count_recent": 0, "recent_years": RECENT_YEARS,
        "last_seen": None, "last_seen_change": None, "percentile": None,
        "history_start": hist.index[0].date() if len(hist) else None,
    }
    if hist.empty or value == 0:
        return empty

    same_dir = hist[np.sign(hist) == np.sign(value)]
    bigger = decluster(same_dir[same_dir.abs() >= abs(value)], horizon.days or 0)
    recent_start = at - pd.DateOffset(years=RECENT_YEARS)
    last = bigger.index.max() if len(bigger) else None
    return {
        **empty,
        "rank": len(bigger) + 1,                       # aynı yöndeki olaylar arasında kaçıncı
        "count_all": len(bigger),                      # bundan büyük (aynı yönde) olay sayısı
        "count_recent": int((bigger.index >= recent_start).sum()),
        "last_seen": last.date() if last is not None else None,
        "last_seen_change": float(bigger[last]) if last is not None else None,
        # Geçmiş günlerin yüzde kaçında hareket (yönden bağımsız) bundan küçüktü
        "percentile": float((hist.abs() < abs(value)).mean() * 100),
    }


def analyze_move(values: pd.Series, horizon: Horizon, unit: str, at: pd.Timestamp | None = None) -> dict | None:
    return _analyze_changes(compute_changes(values, horizon, unit), horizon, unit, at)


def _analyze_changes(changes: pd.Series, horizon: Horizon, unit: str, at: pd.Timestamp | None) -> dict | None:
    if changes.empty:
        return None
    at = changes.index[-1] if at is None else pd.Timestamp(at)
    if at not in changes.index:
        return None
    value = float(changes.loc[at])
    sigma = sigma_at(changes, at, horizon)
    z = value / sigma if sigma else None
    return {
        "horizon": horizon.code,
        "label": horizon.label,
        "date": at.date(),
        "change": value,
        "unit": unit,
        "z": z,
        "level": level_for(z),
        **rarity(changes, at, horizon),
    }


def recent_daily_peak(values: pd.Series, unit: str, days: int = RECENT_PEAK_DAYS) -> dict | None:
    """Son `days` gündeki (son gün hariç) en sıra dışı günlük hareket.

    Örnek: Cumartesi günü Bitcoin'in günlük değişimi küçük olabilir ama cuma günü
    %14 çökmüş olabilir. Son günün analizi bunu kaçırır; bu fonksiyon yakalar.
    Sadece 'sıra dışı' (|z| >= 3) ise döner.
    """
    daily = HORIZON_BY_CODE["1G"]
    changes = compute_changes(values, daily, unit)
    if len(changes) < 2:
        return None
    last = changes.index[-1]
    window = changes[(changes.index > last - pd.Timedelta(days=days)) & (changes.index < last)]
    best = None
    for ts in window.index:
        move = _analyze_changes(changes, daily, unit, ts)
        if move and move["z"] is not None and (best is None or abs(move["z"]) > abs(best["z"])):
            best = move
    if best is None or abs(best["z"]) < RECENT_PEAK_MIN_Z:
        return None
    return best


def analyze_indicator(
    values: pd.Series, unit: str, frequency: str = "gunluk", at: pd.Timestamp | None = None
) -> dict:
    """Tüm ufuklar için son hareketin analizi + genel skor (en yüksek |z|).

    `at` verilirse analiz o tarihte yapılmış gibi yapılır: sonraki veriler hiç
    görülmez. Böylece "2008'de bu düşüş o güne kadar ne kadar nadirdi?" sorusu
    geleceği bilmeden cevaplanır (point-in-time analiz).
    """
    if at is not None:
        values = values[values.index <= pd.Timestamp(at)]
    horizons = [HORIZON_BY_CODE[c] for c in HORIZONS_BY_FREQUENCY.get(frequency, HORIZONS_BY_FREQUENCY["gunluk"])]
    moves = [m for h in horizons if (m := analyze_move(values, h, unit)) is not None]
    scored = [m for m in moves if m["z"] is not None]
    top = max(scored, key=lambda m: abs(m["z"])) if scored else None
    return {
        "moves": moves,
        "score": abs(top["z"]) if top else None,
        "score_horizon": top["horizon"] if top else None,
        "level": top["level"] if top else None,
        "recent_peak": recent_daily_peak(values, unit) if frequency == "gunluk" else None,
    }


def forward_change(values: pd.Series, at: pd.Timestamp, days: int, unit: str) -> float | None:
    """`at` tarihinden `days` gün sonrasına değişim (veri o kadar ileri gitmiyorsa None)."""
    at = pd.Timestamp(at)
    if values.empty or at + pd.Timedelta(days=days) > values.index[-1]:
        return None
    start, end = values.asof(at), values.asof(at + pd.Timedelta(days=days))
    if pd.isna(start) or pd.isna(end):
        return None
    return float((end - start) * 100) if unit == "bp" else float((end / start - 1) * 100)


def top_moves(
    values: pd.Series, horizon: Horizon, unit: str, direction: str, limit: int = 10,
    forward_days: int = FORWARD_DAYS,
) -> list[dict]:
    """Tarihteki en büyük (olay bazında tekilleştirilmiş) hareketler ve sonrasında ne olduğu."""
    changes = compute_changes(values, horizon, unit)
    same_dir = changes[changes < 0] if direction == "down" else changes[changes > 0]
    episodes = decluster(same_dir, horizon.days or 0, limit=limit)

    last_date = values.index[-1]
    result = []
    for ts, change in episodes.items():
        after = None
        target = ts + pd.Timedelta(days=forward_days)
        if target <= last_date:
            end_value = float(values.asof(target))
            start_value = float(values.loc[ts])
            after = (end_value - start_value) * 100 if unit == "bp" else (end_value / start_value - 1) * 100
        result.append({
            "date": ts.date(),
            "change": float(change),
            "value": float(values.loc[ts]),
            "after_change": after,
        })
    return result
