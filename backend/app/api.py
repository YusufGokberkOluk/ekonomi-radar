"""Veri servisi (FastAPI).

Çalıştırma (backend klasöründen):
    uvicorn app.api:app --reload
Otomatik dokümantasyon: http://localhost:8000/docs
"""

import datetime as dt
from collections.abc import Iterator
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import analysis, econ_calendar, news, onchain, services, summary
from .config import CORS_ORIGINS
from .db import SessionLocal, init_db
from .indicators import CATEGORY_LABELS
from .models import Indicator, Observation


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="Ekonomi Radar API", version="0.3.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_methods=["GET"],
    allow_headers=["*"],
)


def get_session() -> Iterator[Session]:
    with SessionLocal() as session:
        yield session


# --- Yanıt şemaları ---

class IndicatorSummary(BaseModel):
    code: str
    name: str
    category: str
    unit: str
    frequency: str
    description: str
    last_date: dt.date | None
    last_value: float | None
    prev_value: float | None
    change: float | None       # son değer - önceki değer
    change_pct: float | None   # yüzde değişim (yüzde birimli göstergelerde boş)
    change_bp: float | None    # baz puan değişim (sadece yüzde birimli göstergeler)
    observations: int
    last_fetched_at: dt.datetime | None
    last_error: str | None


class Point(BaseModel):
    date: dt.date
    value: float


class Series(BaseModel):
    code: str
    name: str
    unit: str
    points: list[Point]


class Move(BaseModel):
    horizon: str                 # 1G | 1H | 1A
    label: str                   # "1 gün" ...
    date: dt.date
    change: float
    unit: str                    # "%" | "bp"
    z: float | None              # sıra dışılık skoru
    level: str | None            # normal | dikkat | sira_disi | asiri
    rank: int | None             # aynı yöndeki tarihsel olaylar arasında kaçıncı büyük
    count_all: int               # tarihte bundan büyük (aynı yönde) olay sayısı
    count_recent: int            # son `recent_years` yılda
    recent_years: int
    last_seen: dt.date | None    # bundan büyüğü en son ne zaman oldu
    last_seen_change: float | None
    percentile: float | None     # geçmiş günlerin %'sinde hareket bundan küçüktü
    history_start: dt.date | None


class OverviewItem(BaseModel):
    code: str
    name: str
    category: str
    unit: str
    frequency: str
    description: str
    last_date: dt.date | None
    last_value: float | None
    score: float | None          # en yüksek |z|
    score_horizon: str | None
    level: str | None
    moves: list[Move]
    recent_peak: Move | None     # son 7 günde sıra dışı bir günlük hareket varsa
    last_error: str | None


class SnapshotItem(OverviewItem):
    after_change: float | None   # sonraki `after_days` günde değişim
    after_days: int
    change_unit: str


class HistoricalMove(BaseModel):
    date: dt.date
    change: float
    value: float
    after_change: float | None   # sonraki 30 günde ne oldu


class HistoricalMoves(BaseModel):
    code: str
    name: str
    horizon: str
    direction: str
    unit: str
    forward_days: int
    moves: list[HistoricalMove]


class Fact(BaseModel):
    label: str
    value: str


class Pillar(BaseModel):
    key: str
    title: str
    status: str
    tone: Literal["olumlu", "notr", "olumsuz"]
    summary: str
    facts: list[Fact]
    codes: list[str]


class BigPicture(BaseModel):
    overall: str
    counts: dict[str, int]
    pillars: list[Pillar]


class CalendarEvent(BaseModel):
    date: dt.date
    title: str
    kind: str                    # merkez_bankasi | veri
    country: str
    code: str
    note: str
    source: str


class Calendar(BaseModel):
    start: dt.date
    end: dt.date
    events: list[CalendarEvent]
    warning: str | None


class EventInfo(BaseModel):
    slug: str
    date: dt.date
    title: str
    summary: str
    tags: list[str]
    focus: list[str]


class ChartSeries(BaseModel):
    code: str
    name: str
    mode: Literal["endeks", "bp"]   # endeks: olay öncesi = 100; bp: olay öncesine göre baz puan
    points: list[Point]


class EventDetail(BaseModel):
    event: EventInfo
    snapshot: list[SnapshotItem]
    chart: list[ChartSeries]


class SnapshotResponse(BaseModel):
    date: dt.date
    items: list[SnapshotItem]


class OnchainTx(BaseModel):
    txid: str | None
    confirmed: bool
    block_time: int | None
    direction: Literal["giris", "cikis"]
    btc: float


class GenesisStatus(BaseModel):
    address: str
    balance_btc: float
    received_btc: float
    tx_count: int
    outgoing_count: int
    satoshi_moved: bool
    pending_tx_count: int
    recent: list[OnchainTx]
    explorer_url: str
    updated_at: dt.datetime


class SummaryResponse(BaseModel):
    available: bool
    text: str | None
    data_date: dt.date | None
    model: str | None
    created_at: dt.datetime | None
    reason: str | None


class NewsOut(BaseModel):
    id: int
    source: str
    source_name: str
    category: str                # ekonomi | kripto | doviz | emtia | borsa | faiz | piyasalar
    title: str
    summary: str
    link: str
    image: str | None
    published_at: dt.datetime    # UTC
    tags: list[str]              # haberde geçen gösterge kodları


class NewsList(BaseModel):
    items: list[NewsOut]
    refreshed_at: dt.datetime | None
    errors: dict[str, str]       # erişilemeyen akışlar


class CoMover(BaseModel):
    code: str
    name: str
    change: float
    unit: str
    z: float
    horizon: str


class SimilarMove(BaseModel):
    date: dt.date
    change: float
    after_change: float


class SimilarHistory(BaseModel):
    count: int
    up: int
    down: int
    median_after: float
    forward_days: int
    unit: str
    items: list[SimilarMove]


class Story(BaseModel):
    slug: str
    code: str
    name: str
    category: str
    kicker: str
    headline: str
    dek: str
    date: dt.date
    level: str
    z: float | None
    horizon: str
    change: float
    unit: str
    value: float | None
    value_unit: str
    body: list[str]
    facts: list[Fact]
    similar: SimilarHistory | None
    co_movers: list[CoMover]
    related: list[str]
    pillar: Pillar | None
    spark: list[tuple[dt.date, float]]


class Meta(BaseModel):
    categories: dict[str, str]
    data_version: str
    indicator_count: int
    observation_count: int
    last_fetched_at: dt.datetime | None


def find_indicator(session: Session, code: str) -> Indicator:
    ind = session.scalar(select(Indicator).where(Indicator.code == code.upper()))
    if ind is None:
        raise HTTPException(status_code=404, detail=f"Gösterge bulunamadı: {code}")
    return ind


# --- Uç noktalar ---

@app.get("/api/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/api/meta", response_model=Meta)
def meta(session: Session = Depends(get_session)) -> Meta:
    last, n = session.execute(select(func.max(Indicator.last_fetched_at), func.count(Indicator.id))).one()
    obs = session.scalar(select(func.count()).select_from(Observation))
    return Meta(categories=CATEGORY_LABELS, data_version=services.data_version(session),
                indicator_count=n, observation_count=obs, last_fetched_at=last)


@app.get("/api/indicators", response_model=list[IndicatorSummary])
def list_indicators(session: Session = Depends(get_session)) -> list[IndicatorSummary]:
    counts = dict(
        session.execute(
            select(Observation.indicator_id, func.count()).group_by(Observation.indicator_id)
        ).all()
    )
    result = []
    for ind in session.scalars(select(Indicator).order_by(Indicator.id)):
        last_two = session.execute(
            select(Observation.date, Observation.value)
            .where(Observation.indicator_id == ind.id)
            .order_by(Observation.date.desc())
            .limit(2)
        ).all()
        last = last_two[0] if last_two else None
        prev = last_two[1] if len(last_two) > 1 else None
        change = change_pct = change_bp = None
        if last and prev:
            change = last.value - prev.value
            if analysis.change_unit(ind.unit) == "bp":
                change_bp = round(change * 100, 8)
            elif prev.value:
                change_pct = change / prev.value * 100
        result.append(
            IndicatorSummary(
                code=ind.code, name=ind.name, category=ind.category, unit=ind.unit,
                frequency=ind.frequency or "gunluk", description=ind.description,
                last_date=last.date if last else None,
                last_value=last.value if last else None,
                prev_value=prev.value if prev else None,
                change=change, change_pct=change_pct, change_bp=change_bp,
                observations=counts.get(ind.id, 0),
                last_fetched_at=ind.last_fetched_at, last_error=ind.last_error,
            )
        )
    return result


@app.get("/api/indicators/{code}/series", response_model=Series)
def get_series(
    code: str,
    start: dt.date | None = Query(None, description="YYYY-AA-GG"),
    end: dt.date | None = Query(None, description="YYYY-AA-GG"),
    session: Session = Depends(get_session),
) -> Series:
    ind = find_indicator(session, code)
    query = select(Observation.date, Observation.value).where(Observation.indicator_id == ind.id)
    if start:
        query = query.where(Observation.date >= start)
    if end:
        query = query.where(Observation.date <= end)
    rows = session.execute(query.order_by(Observation.date)).all()
    return Series(code=ind.code, name=ind.name, unit=ind.unit,
                  points=[Point(date=r.date, value=r.value) for r in rows])


@app.get("/api/overview", response_model=list[OverviewItem])
def overview(session: Session = Depends(get_session)) -> list[dict]:
    """"Bugün ne oldu?": tüm göstergeler, sıra dışılık skoruna göre büyükten küçüğe."""
    return services.overview(session)


@app.get("/api/indicators/{code}/analysis", response_model=OverviewItem)
def indicator_analysis(code: str, session: Session = Depends(get_session)) -> dict:
    ind = find_indicator(session, code)
    for item in services.overview(session):
        if item["code"] == ind.code:
            return item
    raise HTTPException(status_code=404, detail=f"Gösterge bulunamadı: {code}")


@app.get("/api/indicators/{code}/moves", response_model=HistoricalMoves)
def historical_moves(
    code: str,
    horizon: Literal["1G", "1H", "1A"] = "1G",
    direction: Literal["down", "up"] = "down",
    limit: int = Query(10, ge=1, le=100),
    session: Session = Depends(get_session),
) -> HistoricalMoves:
    """Tarihteki en büyük düşüşler/yükselişler (olay bazında) ve sonraki 30 günde ne olduğu."""
    ind = find_indicator(session, code)
    data = services.load_all(session)
    if ind.code not in data:  # yeni eklendi, analizi arka planda hazırlanıyor
        raise HTTPException(status_code=404, detail=f"Analiz henüz hazır değil: {code}")
    meta, values = data[ind.code]
    unit = analysis.change_unit(meta["unit"])
    moves = analysis.top_moves(values, analysis.HORIZON_BY_CODE[horizon], unit, direction, limit)
    return HistoricalMoves(code=ind.code, name=ind.name, horizon=horizon, direction=direction,
                           unit=unit, forward_days=analysis.FORWARD_DAYS, moves=moves)


@app.get("/api/big-picture", response_model=BigPicture)
def big_picture(session: Session = Depends(get_session)) -> dict:
    """Piyasanın havası: para politikası, getiri eğrisi, likidite, dolar, stres..."""
    return services.big_picture(session)


@app.get("/api/calendar", response_model=Calendar)
def calendar(days: int = Query(60, ge=1, le=400)) -> dict:
    """Yaklaşan merkez bankası kararları ve (FRED_API_KEY varsa) ABD veri açıklamaları."""
    data = econ_calendar.upcoming(days)
    return {"start": data["from"], "end": data["to"], "events": data["events"], "warning": data["warning"]}


@app.get("/api/snapshot", response_model=SnapshotResponse)
def snapshot(date: dt.date = Query(..., description="YYYY-AA-GG"),
             session: Session = Depends(get_session)) -> dict:
    """O gün ne oldu? Tüm göstergeler, o güne kadarki veriyle analiz edilir."""
    return {"date": date, "items": services.snapshot(session, date)}


@app.get("/api/news", response_model=NewsList)
def news_list(
    limit: int = Query(60, ge=1, le=200),
    category: str | None = Query(None, description="ekonomi, kripto, doviz, emtia, borsa, faiz, piyasalar"),
    code: str | None = Query(None, description="Bu göstergeyle ilgili haberler (ör. BTC)"),
    image: bool | None = Query(None, description="Sadece fotoğraflı haberler"),
    session: Session = Depends(get_session),
) -> dict:
    """Ekonomi basınından son haberler (akışlar 10 dakikada bir yenilenir)."""
    state = news.refresh(session)
    rows = news.latest(session, limit=limit, category=category, code=code.upper() if code else None,
                       with_image=image)
    return {"items": [news.to_dict(r) for r in rows], "refreshed_at": state["at"], "errors": state["errors"]}


@app.get("/api/stories", response_model=list[Story])
def stories(session: Session = Depends(get_session)) -> list[dict]:
    """Radar analizleri: sıra dışı ve taze hareketlerden otomatik yazılan haberler."""
    return services.stories(session)


@app.get("/api/stories/{slug}", response_model=Story)
def story(slug: str, session: Session = Depends(get_session)) -> dict:
    for s in services.stories(session):
        if s["slug"] == slug.lower():
            return s
    raise HTTPException(status_code=404, detail=f"Analiz bulunamadı: {slug}")


@app.get("/api/events", response_model=list[EventInfo])
def events() -> list[dict]:
    return services.list_events()


@app.get("/api/events/{slug}", response_model=EventDetail)
def event_detail(slug: str, session: Session = Depends(get_session)) -> dict:
    detail = services.event_detail(session, slug)
    if detail is None:
        raise HTTPException(status_code=404, detail=f"Olay bulunamadı: {slug}")
    return detail


@app.get("/api/onchain/genesis", response_model=GenesisStatus)
def genesis(session: Session = Depends(get_session)) -> dict:
    """Satoshi'nin genesis adresi: Giriş mi var, çıkış mı?"""
    status = onchain.load(session)
    if status is None:
        raise HTTPException(status_code=503, detail="Veri henüz alınmadı; bir sonraki güncellemede gelecek.")
    return status


@app.get("/api/summary", response_model=SummaryResponse)
def ai_summary(session: Session = Depends(get_session)) -> dict:
    """Yapay zekâ özeti (Claude). Veri tarihi başına bir kez üretilip saklanır."""
    items = services.overview(session)
    daily = [i["last_date"] for i in items if i["last_date"] and i["frequency"] == "gunluk"]
    if not daily:
        return {"available": False, "text": None, "data_date": None, "model": None,
                "created_at": None, "reason": "Henüz veri yok."}
    data_date = max(daily)
    return summary.get_or_create(
        session, data_date, lambda: summary.build_payload(items, services.big_picture(session))
    )
