"""Servis katmanı: veriyi yükler, analizleri hesaplar, sonuçları önbelleğe alır.

API uç noktaları ince kalır; asıl iş burada. Önbellek anahtarı "veri sürümü"dür
(göstergelerin son güncellenme zamanı). Veri çekme betiği yeni veri yazınca sürüm
değişir ve hesaplar kendiliğinden yenilenir.
"""

import datetime as dt
import threading
from collections import OrderedDict

import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import analysis, big_picture as bp, stories as st
from .events import EVENT_BY_SLUG, EVENTS
from .models import Indicator, Observation

_lock = threading.Lock()
_cache: dict[str, tuple[str, object]] = {}
_snapshots: "OrderedDict[tuple[str, dt.date], list[dict]]" = OrderedDict()
SNAPSHOT_CACHE_SIZE = 64


def data_version(session: Session) -> str:
    last, n, errors, error_len = session.execute(select(
        func.max(Indicator.last_fetched_at), func.count(Indicator.id),
        # Başarısız güncelleme last_fetched_at'i değiştirmez; hata durumu da anahtara girsin.
        func.count(Indicator.last_error), func.sum(func.length(Indicator.last_error)),
    )).one()
    # Motor kimliği: testlerde ya da farklı veritabanlarında önbellek karışmasın
    return f"{id(session.get_bind())}:{last}:{n}:{errors}:{error_len}"


def _cached(session: Session, key: str, build):
    version = data_version(session)
    with _lock:
        hit = _cache.get(key)
        if hit and hit[0] == version:
            return hit[1]
    value = build()
    with _lock:
        _cache[key] = (version, value)
    return value


def clear_cache() -> None:
    with _lock:
        _cache.clear()
        _snapshots.clear()


def indicator_meta(ind: Indicator) -> dict:
    return {
        "code": ind.code, "name": ind.name, "category": ind.category, "unit": ind.unit,
        "frequency": ind.frequency or "gunluk", "description": ind.description,
        "source": ind.source, "last_fetched_at": ind.last_fetched_at, "last_error": ind.last_error,
    }


def load_all(session: Session) -> dict[str, tuple[dict, pd.Series]]:
    """Tüm göstergeler: kod -> (bilgiler, seri)."""
    def build():
        indicators = list(session.scalars(select(Indicator).order_by(Indicator.id)))
        rows = session.execute(
            select(Observation.indicator_id, Observation.date, Observation.value)
            .order_by(Observation.indicator_id, Observation.date)
        ).all()
        by_id: dict[int, list] = {}
        for r in rows:
            by_id.setdefault(r.indicator_id, []).append((r.date, r.value))
        return {ind.code: (indicator_meta(ind), analysis.to_series(by_id.get(ind.id, []))) for ind in indicators}
    return _cached(session, "all", build)


def _analyze(meta: dict, values: pd.Series, at: dt.date | None = None) -> dict:
    unit = analysis.change_unit(meta["unit"])
    if at is not None:
        values = values[values.index <= pd.Timestamp(at)]
    if values.empty:
        return {"moves": [], "score": None, "score_horizon": None, "level": None, "recent_peak": None,
                "last_date": None, "last_value": None}
    result = analysis.analyze_indicator(values, unit, meta["frequency"])
    return {**result, "last_date": values.index[-1].date(), "last_value": float(values.iloc[-1])}


def _sorted_by_score(items: list[dict]) -> list[dict]:
    return sorted(items, key=lambda i: i["score"] if i["score"] is not None else -1, reverse=True)


def overview(session: Session) -> list[dict]:
    def build():
        items = [{**meta, **_analyze(meta, values)} for meta, values in load_all(session).values()]
        return _sorted_by_score(items)
    return _cached(session, "overview", build)


def big_picture(session: Session) -> dict:
    return _cached(session, "big_picture",
                   lambda: bp.build({code: s for code, (_, s) in load_all(session).items()}))


def stories(session: Session) -> list[dict]:
    """Radar analizleri. Anahtar bugünün tarihini de içerir: tazelik penceresi her gün kayar."""
    def build():
        series = {code: s for code, (_, s) in load_all(session).items()}
        return st.build_all(overview(session), series, big_picture(session))
    return _cached(session, f"stories:{dt.date.today()}", build)


def snapshot(session: Session, day: dt.date, forward_days: int = analysis.FORWARD_DAYS) -> list[dict]:
    """Belirli bir günde tüm göstergeler ne yaptı? O güne kadarki veriyle (geleceği bilmeden).

    Göstergenin o gün işlemi yoksa (tatil, hafta sonu) önceki son işlem günü kullanılır;
    çok eskiyse (7 günden fazla) gösterge atlanır. Ayrıca sonraki 30 günde ne olduğu eklenir.
    """
    version = data_version(session)
    key = (version, day)
    with _lock:
        if key in _snapshots:
            _snapshots.move_to_end(key)
            return _snapshots[key]
    items = []
    for meta, values in load_all(session).values():
        result = _analyze(meta, values, at=day)
        last = result["last_date"]
        if last is None or (day - last).days > 7:
            continue
        unit = analysis.change_unit(meta["unit"])
        items.append({
            **meta, **result,
            "after_change": analysis.forward_change(values, pd.Timestamp(last), forward_days, unit),
            "after_days": forward_days,
            "change_unit": unit,
        })
    items = _sorted_by_score(items)
    with _lock:
        _snapshots[key] = items
        while len(_snapshots) > SNAPSHOT_CACHE_SIZE:
            _snapshots.popitem(last=False)
    return items


def window_series(session: Session, codes: list[str], center: dt.date,
                  before_days: int = 30, after_days: int = 60) -> list[dict]:
    """Olay grafiği için: her gösterge, olaydan önceki son değer = 100 olacak şekilde ölçeklenir.

    Farklı birimlerdeki göstergeler (BTC dolar, VIX puan) aynı grafikte kıyaslanabilsin
    diye. Faizler (yüzde birimli) ölçeklenmez; değişim baz puan olarak verilir.
    """
    data = load_all(session)
    start = pd.Timestamp(center - dt.timedelta(days=before_days))
    end = pd.Timestamp(center + dt.timedelta(days=after_days))
    out = []
    for code in codes:
        if code not in data:
            continue
        meta, values = data[code]
        window = values[(values.index >= start) & (values.index <= end)]
        before = values[values.index < pd.Timestamp(center)]
        if window.empty or before.empty:
            continue
        base = float(before.iloc[-1])
        if analysis.change_unit(meta["unit"]) == "bp":
            points = [{"date": ts.date(), "value": (v - base) * 100} for ts, v in window.items()]
            mode = "bp"
        else:
            points = [{"date": ts.date(), "value": v / base * 100} for ts, v in window.items()]
            mode = "endeks"
        out.append({"code": code, "name": meta["name"], "mode": mode, "points": points})
    return out


def event_detail(session: Session, slug: str) -> dict | None:
    event = EVENT_BY_SLUG.get(slug)
    if event is None:
        return None
    return {
        "event": event_dict(event),
        "snapshot": snapshot(session, event.date),
        "chart": window_series(session, list(event.focus), event.date),
    }


def event_dict(event) -> dict:
    return {"slug": event.slug, "date": event.date, "title": event.title, "summary": event.summary,
            "tags": list(event.tags), "focus": list(event.focus)}


def list_events() -> list[dict]:
    return [event_dict(e) for e in sorted(EVENTS, key=lambda e: e.date, reverse=True)]
