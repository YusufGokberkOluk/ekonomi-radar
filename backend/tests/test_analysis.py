import datetime as dt

import numpy as np
import pandas as pd
import pytest

from app import analysis as A

DAILY, WEEKLY, MONTHLY = (A.HORIZON_BY_CODE[c] for c in ("1G", "1H", "1A"))


def series(values, start="2020-01-01", freq="D"):
    idx = pd.date_range(start, periods=len(values), freq=freq)
    return pd.Series(np.asarray(values, dtype=float), index=idx)


def noisy(n, seed=0, vol=0.01, start="2015-01-01", freq="D"):
    """Rastgele ama tekrarlanabilir bir fiyat serisi."""
    rng = np.random.default_rng(seed)
    return series(100 * np.exp(np.cumsum(rng.normal(0, vol, n))), start=start, freq=freq)


# --- Değişim hesapları ---

def test_daily_change_percent_and_basis_points():
    s = series([100.0, 110.0, 99.0])
    assert A.compute_changes(s, DAILY, "%").round(6).tolist() == [10.0, -10.0]
    rates = series([5.00, 5.10, 5.05])
    assert A.compute_changes(rates, DAILY, "bp").tolist() == [10.0, -5.0]


def test_weekly_change_uses_calendar_days_for_both_crypto_and_stocks():
    crypto = series(range(100, 121))                    # her gün
    stocks = series(range(100, 115), freq="B")          # sadece hafta içi
    c = A.compute_changes(crypto, WEEKLY, "%")
    s = A.compute_changes(stocks, WEEKLY, "%")
    # İkisinde de "1 hafta" = 7 takvim günü önceki değer
    assert c.iloc[-1] == pytest.approx((120 / 113 - 1) * 100)
    last = stocks.index[-1]
    base = stocks.asof(last - pd.Timedelta(days=7))
    assert s.iloc[-1] == pytest.approx((stocks.iloc[-1] / base - 1) * 100)


def test_change_unit_by_unit():
    assert A.change_unit("yuzde") == "bp"
    assert A.change_unit("usd") == "%"


def test_weekly_series_skips_daily_horizon():
    weekly = series(range(100, 160), freq="7D")
    result = A.analyze_indicator(weekly, "%", frequency="haftalik")
    assert [m["horizon"] for m in result["moves"]] == ["1H", "1A"]
    assert result["recent_peak"] is None


def test_point_in_time_analysis_ignores_future():
    values = noisy(600, vol=0.01)
    at = values.index[400]
    past = A.analyze_indicator(values, "%", at=at)
    assert past["moves"][0]["date"] == at.date()
    assert A.analyze_indicator(values.iloc[:401], "%")["moves"] == past["moves"]


def test_forward_change():
    s = series([100, 100, 110, 120], freq="10D")
    assert A.forward_change(s, s.index[0], 20, "%") == pytest.approx(10.0)
    assert A.forward_change(s, s.index[-1], 20, "%") is None


def test_float_noise_is_rounded():
    rates = series([5.07, 5.08])
    assert A.compute_changes(rates, DAILY, "bp").iloc[-1] == 1.0


# --- Tekilleştirme (declustering) ---

def test_decluster_merges_overlapping_windows():
    idx = pd.to_datetime(["2020-01-01", "2020-01-03", "2020-01-05", "2020-02-01"])
    ch = pd.Series([-10.0, -12.0, -9.0, -11.0], index=idx)
    picked = A.decluster(ch, min_gap_days=7)
    # 1-5 Ocak aynı olay -> en büyüğü (-12) temsilci; Şubat ayrı olay
    assert picked.tolist() == [-12.0, -11.0]


def test_decluster_without_gap_keeps_everything_sorted_by_size():
    ch = pd.Series([-1.0, 3.0, -2.0], index=pd.date_range("2020-01-01", periods=3))
    assert A.decluster(ch, 0).tolist() == [3.0, -2.0, -1.0]
    assert A.decluster(ch, 0, limit=2).tolist() == [3.0, -2.0]


# --- Nadirlik ve skor ---

def test_rarity_counts_bigger_same_direction_events_only():
    values = noisy(800, vol=0.005)
    values.iloc[300:] *= 0.85   # gün 300: -%15
    values.iloc[500:] *= 1.20   # gün 500: +%20 (ters yön, sayılmamalı)
    values.iloc[700:] *= 0.90   # gün 700: -%10 (bundan küçük, sayılmamalı)
    values.iloc[-1] *= 0.88     # son gün: -%12
    ch = A.compute_changes(values, DAILY, "%")
    r = A.rarity(ch, ch.index[-1], DAILY)
    assert r["count_all"] == 1 and r["rank"] == 2
    assert r["last_seen"] == values.index[300].date()
    assert r["last_seen_change"] == pytest.approx(ch.loc[values.index[300]])


def test_rarity_ignores_overlapping_days_of_the_same_episode():
    values = noisy(400, vol=0.002)
    for i in range(-4, 0):       # son 4 gün her gün -%5: tek bir çöküş haftası
        values.iloc[i:] *= 0.95
    ch = A.compute_changes(values, WEEKLY, "%")
    r = A.rarity(ch, ch.index[-1], WEEKLY)
    # Önceki 3 günün haftalık değişimleri de büyük ama aynı olay -> sayılmamalı
    assert r["count_all"] == 0 and r["rank"] == 1


def test_sigma_excludes_current_move():
    values = noisy(400, vol=0.01)
    values.iloc[-1] *= 0.5  # dev düşüş
    ch = A.compute_changes(values, DAILY, "%")
    sigma = A.sigma_at(ch, ch.index[-1], DAILY)
    assert sigma == pytest.approx(ch.iloc[:-1].tail(365).std(), rel=0.05)
    assert sigma < 2  # dev hareket kendi ölçüsünü şişirmemeli


def test_analyze_indicator_scores_and_flags_recent_peak():
    values = noisy(600, vol=0.01)
    values.iloc[-3:] *= 0.80   # 3 gün önce -%20
    result = A.analyze_indicator(values, "%")
    assert [m["horizon"] for m in result["moves"]] == ["1G", "1H", "1A"]
    peak = result["recent_peak"]
    assert peak is not None and peak["date"] == values.index[-3].date()
    assert peak["level"] == "asiri"
    assert result["score_horizon"] in ("1H", "1A")  # son gün sakin, hafta/ay sert


def test_no_recent_peak_when_calm():
    assert A.analyze_indicator(noisy(600, vol=0.01), "%")["recent_peak"] is None


@pytest.mark.parametrize("z,level", [(None, None), (0.5, "normal"), (-2.5, "dikkat"), (3.2, "sira_disi"), (-7, "asiri")])
def test_levels(z, level):
    assert A.level_for(z) == level


def test_short_history_has_no_score():
    m = A.analyze_move(series([100, 101, 99]), DAILY, "%")
    assert m["z"] is None and m["level"] is None


# --- Tarihteki en büyük hareketler ---

def test_top_moves_with_forward_change():
    values = noisy(300, vol=0.001)
    values.iloc[100:] *= 0.80
    values.iloc[200:] *= 0.90
    moves = A.top_moves(values, DAILY, "%", "down", limit=2, forward_days=30)
    assert [m["date"] for m in moves] == [values.index[100].date(), values.index[200].date()]
    expected_after = (values.asof(values.index[100] + pd.Timedelta(days=30)) / values.iloc[100] - 1) * 100
    assert moves[0]["after_change"] == pytest.approx(expected_after)


def test_top_moves_after_change_is_none_near_the_end():
    values = noisy(100, vol=0.001)
    values.iloc[-5:] *= 0.7
    moves = A.top_moves(values, DAILY, "%", "down", limit=1)
    assert moves[0]["date"] == values.index[-5].date() and moves[0]["after_change"] is None


def test_to_series_sorts_and_dedups():
    rows = [(dt.date(2020, 1, 2), 2.0), (dt.date(2020, 1, 1), 1.0), (dt.date(2020, 1, 2), 3.0)]
    s = A.to_series(rows)
    assert s.tolist() == [1.0, 3.0]
