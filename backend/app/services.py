"""Servis katmanı: veriyi yükler, analizleri hesaplar, sonuçları önbelleğe alır.

API uç noktaları ince kalır; asıl iş burada. Önbellek anahtarı "veri sürümü"dür
(göstergelerin son güncellenme zamanı). Veri çekme betiği yeni veri yazınca sürüm
değişir ve hesaplar kendiliğinden yenilenir.

Hesap, yayındaki küçük işlemcide on saniyeler sürebiliyor. Bu yüzden:
- Aynı anda tek bir hesap yapılır; diğer istekler onu bekler, aynı işi tekrarlamaz.
- Elde önceki sonuç varsa hemen o döndürülür, yenisi arka planda hazırlanır.
"""

import datetime as dt
import logging
import threading
from collections import OrderedDict
from dataclasses import dataclass

import pandas as pd
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from . import analysis, big_picture as bp, stories as st
from .events import EVENT_BY_SLUG, EVENTS
from .models import Indicator, Observation

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Computed:
    """Tek bir veri sürümünden hesaplanan her şey. Parçalar ayrı ayrı yenilenmez; yoksa
    yeni sürüm etiketli bir sonuç eski seriden hesaplanmış olabilirdi."""

    engine: Engine
    version: str
    data: dict[str, tuple[dict, pd.Series]]
    overview: list[dict]
    big_picture: dict
    stories: dict[dt.date, list[dict]]  # tazelik penceresi her gün kaydığı için güne göre


_lock = threading.Lock()  # aşağıdaki değişkenleri korur, kısa tutulur
_build_lock = threading.Lock()  # aynı anda tek hesap
_current: Computed | None = None
_refreshing = False
_snapshots: "OrderedDict[tuple[str, dt.date], list[dict]]" = OrderedDict()
SNAPSHOT_CACHE_SIZE = 64


def data_version(session: Session) -> str:
    last, n, errors, error_len = session.execute(select(
        func.max(Indicator.last_fetched_at), func.count(Indicator.id),
        # Başarısız güncelleme last_fetched_at'i değiştirmez; hata durumu da anahtara girsin.
        func.count(Indicator.last_error), func.sum(func.length(Indicator.last_error)),
    )).one()
    return f"{last}:{n}:{errors}:{error_len}"


def _compute(engine: Engine) -> Computed:
    with Session(engine) as session:
        # Sürüm veriden önce okunur: arada yeni veri yazılırsa sonraki istek yeniden hesaplatır.
        version = data_version(session)
        data = _load_all(session)
    overview = _sorted_by_score([{**meta, **_analyze(meta, values)} for meta, values in data.values()])
    series = {code: s for code, (_, s) in data.items()}
    big_picture = bp.build(series)
    today = dt.date.today()
    return Computed(engine, version, data, overview, big_picture,
                    {today: st.build_all(overview, series, big_picture)})


def _build(engine: Engine, version: str) -> Computed:
    """Hesapla ve sakla. Beklerken başka bir istek aynı sürümü hazırladıysa onu kullan."""
    global _current
    with _build_lock:
        current = _current
        if current and current.engine is engine and current.version == version:
            return current
        result = _compute(engine)
        with _lock:
            _current = result
        return result


def _refresh_in_background(engine: Engine, version: str) -> None:
    global _refreshing
    with _lock:
        if _refreshing:
            return
        _refreshing = True

    def work():
        global _refreshing
        try:
            _build(engine, version)
        except Exception:  # eski sonuç kalır, sonraki istek yeniden dener
            log.exception("Analizler yenilenemedi")
        finally:
            with _lock:
                _refreshing = False

    threading.Thread(target=work, name="analiz-yenile", daemon=True).start()


def computed(session: Session) -> Computed:
    engine, version = session.get_bind(), data_version(session)
    current = _current
    if current is None or current.engine is not engine:
        return _build(engine, version)
    if current.version != version:
        _refresh_in_background(engine, version)
    return current


def clear_cache() -> None:
    global _current
    with _lock:
        _current = None
        _snapshots.clear()


def indicator_meta(ind: Indicator) -> dict:
    return {
        "code": ind.code, "name": ind.name, "category": ind.category, "unit": ind.unit,
        "frequency": ind.frequency or "gunluk", "description": ind.description,
        "source": ind.source, "last_fetched_at": ind.last_fetched_at, "last_error": ind.last_error,
    }


def _load_all(session: Session) -> dict[str, tuple[dict, pd.Series]]:
    indicators = list(session.scalars(select(Indicator).order_by(Indicator.id)))
    rows = session.execute(
        select(Observation.indicator_id, Observation.date, Observation.value)
        .order_by(Observation.indicator_id, Observation.date)
    ).all()
    by_id: dict[int, list] = {}
    for r in rows:
        by_id.setdefault(r.indicator_id, []).append((r.date, r.value))
    return {ind.code: (indicator_meta(ind), analysis.to_series(by_id.get(ind.id, []))) for ind in indicators}


def load_all(session: Session) -> dict[str, tuple[dict, pd.Series]]:
    """Tüm göstergeler: kod -> (bilgiler, seri)."""
    return computed(session).data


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
    return computed(session).overview


def big_picture(session: Session) -> dict:
    return computed(session).big_picture


def stories(session: Session) -> list[dict]:
    """Radar analizleri. Gün değiştiyse aynı veriden bugüne göre yeniden seçilir."""
    current, today = computed(session), dt.date.today()
    if today not in current.stories:
        series = {code: s for code, (_, s) in current.data.items()}
        current.stories[today] = st.build_all(current.overview, series, current.big_picture)
    return current.stories[today]


def snapshot(session: Session, day: dt.date, forward_days: int = analysis.FORWARD_DAYS) -> list[dict]:
    """Belirli bir günde tüm göstergeler ne yaptı? O güne kadarki veriyle (geleceği bilmeden).

    Göstergenin o gün işlemi yoksa (tatil, hafta sonu) önceki son işlem günü kullanılır;
    çok eskiyse (7 günden fazla) gösterge atlanır. Ayrıca sonraki 30 günde ne olduğu eklenir.
    """
    current = computed(session)
    key = (f"{id(current.engine)}:{current.version}", day)
    with _lock:
        if key in _snapshots:
            _snapshots.move_to_end(key)
            return _snapshots[key]
    items = []
    for meta, values in current.data.values():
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
