"""Veri çekme betiği.

Kullanım (backend klasöründen):
    python -m app.ingest            # artımlı: sadece son günleri çeker
    python -m app.ingest --full     # tüm geçmişi yeniden çeker
    python -m app.ingest --only BTC SP500

Artımlı modda her göstergenin veritabanındaki son tarihinden REFETCH_DAYS gün
geriye gidilir. Kaynaklar son günleri sonradan düzeltebildiği (ve bugünün değeri
gün içinde değiştiği) için bu pencere yeniden yazılır.

Çıkış kodu: tek bir geçici hata işi başarısız saymaz; bir sonraki çalıştırma açığı kapatır.
Bir gösterge STALE_AFTER süresince (yedek kaynağı olmayanlarda 7 gün) güncellenemediyse (ya da --full'da herhangi bir hatada)
kod 1 ile çıkılır, GitHub Actions da e-posta gönderir.
"""

import argparse
import datetime as dt
import math
import sys
import time

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from . import onchain
from .collectors import FETCHERS, Rows
from .data_quality import BAD_POINTS, drop_bad_points
from .db import SessionLocal, init_db
from .indicators import CATALOG, CATALOG_BY_CODE, IndicatorSpec
from .models import Indicator, Observation

REFETCH_DAYS = 10
SOURCE_DOWN_AFTER = 2  # aynı kaynakta art arda bu kadar hata olursa kalanları atla
STALE_AFTER = dt.timedelta(hours=24)  # bu kadar süredir güncellenemeyen gösterge gerçek sorundur
# Yedek kaynağı olmayan FRED serileri: FRED günlerce kapalı kalabiliyor, haftalık/aylık seride önemi az.
STALE_AFTER_BY_CODE = {code: dt.timedelta(days=7) for code in ("HYSPREAD", "FEDBS", "M2")}
CHUNK_SIZE = 2000


def sync_catalog(session: Session, catalog: list[IndicatorSpec] = CATALOG) -> dict[str, Indicator]:
    """Katalogdaki göstergeleri veritabanına ekle ya da bilgilerini güncelle."""
    existing = {ind.code: ind for ind in session.scalars(select(Indicator))}
    for spec in catalog:
        ind = existing.get(spec.code)
        if ind is None:
            ind = Indicator(code=spec.code)
            session.add(ind)
            existing[spec.code] = ind
        if ind.id is not None and (ind.source, ind.source_symbol) != (spec.source, spec.source_symbol):
            # Kaynak değişti: eski kaynağın verisi yenisiyle tek seride karışmasın
            session.execute(delete(Observation).where(Observation.indicator_id == ind.id))
            ind.last_fetched_at = None
        ind.name = spec.name
        ind.category = spec.category
        ind.source = spec.source
        ind.source_symbol = spec.source_symbol
        ind.unit = spec.unit
        ind.frequency = spec.frequency
        ind.description = spec.description
    session.commit()
    return existing


def clean_rows(rows: Rows) -> Rows:
    """Geçersiz değerleri at, aynı tarih birden çok gelirse sonuncuyu tut, tarihe göre sırala."""
    by_date: dict[dt.date, float] = {}
    for day, value in rows:
        if value is None or not math.isfinite(value):
            continue
        by_date[day] = value
    return sorted(by_date.items())


def _insert_fn(session: Session):
    """Veritabanı türüne göre 'varsa güncelle, yoksa ekle' (upsert) destekleyen insert'i seç."""
    if session.get_bind().dialect.name == "postgresql":
        from sqlalchemy.dialects.postgresql import insert
    else:
        from sqlalchemy.dialects.sqlite import insert
    return insert


def upsert_observations(session: Session, indicator_id: int, rows: Rows) -> int:
    rows = clean_rows(rows)
    insert = _insert_fn(session)
    for i in range(0, len(rows), CHUNK_SIZE):
        chunk = [
            {"indicator_id": indicator_id, "date": day, "value": value}
            for day, value in rows[i : i + CHUNK_SIZE]
        ]
        stmt = insert(Observation).values(chunk)
        stmt = stmt.on_conflict_do_update(
            index_elements=["indicator_id", "date"],
            set_={"value": stmt.excluded.value},
        )
        session.execute(stmt)
    session.commit()
    return len(rows)


def delete_bad_points(session: Session, ind: Indicator) -> None:
    """Daha önce yazılmış ama sonradan hatalı olduğu onaylanan noktaları sil."""
    bad = BAD_POINTS.get(ind.code)
    if bad:
        session.execute(
            delete(Observation).where(
                Observation.indicator_id == ind.id, Observation.date.in_(list(bad))
            )
        )
        session.commit()


def last_date(session: Session, indicator_id: int) -> dt.date | None:
    return session.scalar(
        select(func.max(Observation.date)).where(Observation.indicator_id == indicator_id)
    )


def load_rows(session: Session, code: str, start: dt.date | None = None) -> Rows:
    query = (
        select(Observation.date, Observation.value)
        .join(Indicator, Indicator.id == Observation.indicator_id)
        .where(Indicator.code == code)
        .order_by(Observation.date)
    )
    if start is not None:
        query = query.where(Observation.date >= start)
    return [(r.date, r.value) for r in session.execute(query)]


def compute_derived(session: Session, formula: str, start: dt.date | None) -> Rows:
    """Türetilmiş gösterge: "A/B" = A göstergesi / B göstergesi.

    Tarihler birebir örtüşmeyebilir (ör. BIST tatildeyken kur işlem görür). Her A
    tarihi için B'nin o gün veya öncesindeki son değeri kullanılır.
    """
    numerator, _, denominator = formula.partition("/")
    if not denominator:
        raise ValueError(f"Desteklenmeyen formül: {formula}")
    a = load_rows(session, numerator.strip(), start)
    b = load_rows(session, denominator.strip())
    rows, j, last_b = [], 0, None
    for day, value in a:
        while j < len(b) and b[j][0] <= day:
            last_b = b[j][1]
            j += 1
        if last_b:
            rows.append((day, value / last_b))
    return rows


class EmptyFetchError(RuntimeError):
    """Kaynak hiç satır döndürmedi."""


def ingest_indicator(session: Session, ind: Indicator, full: bool = False) -> int:
    start = None
    if not full:
        last = last_date(session, ind.id)
        if last is not None:
            start = last - dt.timedelta(days=REFETCH_DAYS)
    if ind.source == "derived":
        rows = compute_derived(session, ind.source_symbol, start)
    else:
        rows = FETCHERS[ind.source](ind.source_symbol, start)
        # Tekrar çekme penceresi bilinen son günü de kapsar; sağlıklı bir kaynak en az
        # bir satır döndürür. Boş yanıt neredeyse her zaman bağlantı/kaynak sorunudur
        # (yfinance hata fırlatmak yerine boş tablo döndürür). Sessizce "başarılı"
        # saymak yerine hata olarak kaydediyoruz ki arayüzde görünsün.
        if not rows:
            raise EmptyFetchError(
                f"Kaynaktan veri gelmedi ({ind.source}: {ind.source_symbol}). "
                "Bağlantı sorunu ya da kaynak geçici olarak kapalı olabilir."
            )
        spec = CATALOG_BY_CODE.get(ind.code)
        if spec and spec.scale != 1.0:
            rows = [(day, value * spec.scale) for day, value in rows]
    spec = CATALOG_BY_CODE.get(ind.code)
    if spec and spec.min_date:
        cutoff = dt.date.fromisoformat(spec.min_date)
        rows = [(day, value) for day, value in rows if day >= cutoff]
        session.execute(delete(Observation).where(
            Observation.indicator_id == ind.id, Observation.date < cutoff))
    rows = drop_bad_points(ind.code, rows)
    count = upsert_observations(session, ind.id, rows)
    delete_bad_points(session, ind)
    ind.last_fetched_at = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
    ind.last_error = None
    session.commit()
    return count


def is_stale(ind: Indicator) -> bool:
    """Son başarılı güncelleme izin verilen süreden eski mi (ya da hiç olmamış mı)?"""
    now = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
    limit = STALE_AFTER_BY_CODE.get(ind.code, STALE_AFTER)
    return ind.last_fetched_at is None or now - ind.last_fetched_at > limit


def refresh_genesis(session: Session) -> None:
    """Satoshi'nin adresi. Yan bilgi olduğu için hatası işi başarısız saymaz; sayfa son
    başarılı veriyi tarihiyle gösterir."""
    t0 = time.perf_counter()
    try:
        status = onchain.refresh(session)
        print(f"  OK    GENESIS  {status['tx_count']} işlem  ({time.perf_counter() - t0:.1f} sn)")
    except Exception as exc:
        session.rollback()
        print(f"  HATA  GENESIS  {type(exc).__name__}: {exc}  ({time.perf_counter() - t0:.1f} sn)")


def run(codes: list[str] | None = None, full: bool = False) -> bool:
    """Tüm (veya seçilen) göstergeleri çek. Müdahale gerektiren bir sorun yoksa True döner."""
    init_db()
    failed: list[Indicator] = []
    with SessionLocal() as session:
        indicators = sync_catalog(session)
        targets = [indicators[c] for c in (codes or [s.code for s in CATALOG])]
        failures: dict[str, int] = {}  # kaynak -> art arda hata sayısı
        for ind in targets:
            t0 = time.perf_counter()
            if failures.get(ind.source, 0) >= SOURCE_DOWN_AFTER:
                # Kaynak çökmüşse her göstergede zaman aşımını beklemeyelim.
                ind.last_error = f"{ind.source} kaynağına ulaşılamadı; bu güncellemede atlandı."
                session.commit()
                failed.append(ind)
                print(f"  ATLA  {ind.code:<8} {ind.last_error}")
                continue
            try:
                count = ingest_indicator(session, ind, full=full)
                failures[ind.source] = 0
                print(f"  OK    {ind.code:<8} {count:>6} satır  ({time.perf_counter() - t0:.1f} sn)")
            except Exception as exc:  # bir kaynağın hatası diğerlerini durdurmasın
                session.rollback()
                ind.last_error = f"{type(exc).__name__}: {exc}"[:1000]
                session.commit()
                failed.append(ind)
                failures[ind.source] = failures.get(ind.source, 0) + 1
                print(f"  HATA  {ind.code:<8} {ind.last_error}  ({time.perf_counter() - t0:.1f} sn)")
        if codes is None:
            refresh_genesis(session)
        stale = [ind.code for ind in failed if is_stale(ind)]
        recent = [ind.code for ind in failed if ind.code not in stale]
    if recent:
        print(f"Uyarı: bu sefer güncellenemedi, elde yakın tarihli veri var: {', '.join(recent)}")
    if stale:
        print(f"SORUN: uzun süredir güncellenemiyor: {', '.join(stale)}")
    return not (failed if full else stale)


def main() -> None:
    parser = argparse.ArgumentParser(description="Ekonomi Radar veri çekme")
    parser.add_argument("--full", action="store_true", help="tüm geçmişi yeniden çek")
    parser.add_argument("--only", nargs="+", metavar="KOD", help="sadece bu göstergeler")
    args = parser.parse_args()

    valid = {s.code for s in CATALOG}
    if args.only:
        unknown = [c for c in args.only if c not in valid]
        if unknown:
            parser.error(f"bilinmeyen gösterge: {', '.join(unknown)}")

    print(f"Veri çekiliyor ({'tam geçmiş' if args.full else 'artımlı'})...")
    sys.exit(0 if run(args.only, full=args.full) else 1)


if __name__ == "__main__":
    main()
