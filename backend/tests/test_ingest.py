import datetime as dt

import pandas as pd
import pytest
from sqlalchemy import func, select

from app import ingest
from app.data_quality import drop_bad_points, find_suspects
from app.indicators import CATALOG, IndicatorSpec
from app.models import Indicator, Observation

D1, D2, D3 = dt.date(2024, 1, 1), dt.date(2024, 1, 2), dt.date(2024, 1, 3)
SPEC = IndicatorSpec("TEST", "Test", "borsa", "fake", "SYM", "puan", "")


def _values(session, ind_id):
    return session.execute(
        select(Observation.date, Observation.value)
        .where(Observation.indicator_id == ind_id)
        .order_by(Observation.date)
    ).all()


def test_catalog_codes_are_unique():
    codes = [s.code for s in CATALOG]
    assert len(codes) == len(set(codes))


def test_sync_catalog_is_idempotent(session):
    ingest.sync_catalog(session, [SPEC])
    ingest.sync_catalog(session, [SPEC])
    assert session.scalar(select(func.count()).select_from(Indicator)) == 1


def test_upsert_updates_instead_of_duplicating(session):
    ind = ingest.sync_catalog(session, [SPEC])["TEST"]
    ingest.upsert_observations(session, ind.id, [(D1, 1.0), (D2, 2.0)])
    # Aynı tarih tekrar gelir (kaynak düzeltmesi) + yeni bir gün eklenir
    ingest.upsert_observations(session, ind.id, [(D2, 2.5), (D3, 3.0)])
    assert _values(session, ind.id) == [(D1, 1.0), (D2, 2.5), (D3, 3.0)]


def test_clean_rows_drops_invalid_and_keeps_last_duplicate():
    rows = [(D2, 2.0), (D1, float("nan")), (D2, 2.2), (D3, float("inf")), (D1, 1.0)]
    assert ingest.clean_rows(rows) == [(D1, 1.0), (D2, 2.2)]


def test_incremental_fetch_starts_before_last_date(session, monkeypatch):
    ind = ingest.sync_catalog(session, [SPEC])["TEST"]
    ingest.upsert_observations(session, ind.id, [(D1, 1.0), (D2, 2.0)])
    seen = {}

    def fake_fetch(symbol, start):
        seen["start"] = start
        return [(D3, 3.0)]

    monkeypatch.setitem(ingest.FETCHERS, "fake", fake_fetch)
    ingest.ingest_indicator(session, ind)
    assert seen["start"] == D2 - dt.timedelta(days=ingest.REFETCH_DAYS)
    assert ind.last_fetched_at is not None and ind.last_error is None


def test_empty_fetch_is_an_error_not_a_success(session, monkeypatch):
    ind = ingest.sync_catalog(session, [SPEC])["TEST"]
    ingest.upsert_observations(session, ind.id, [(D1, 1.0)])
    monkeypatch.setitem(ingest.FETCHERS, "fake", lambda s, start: [])
    with pytest.raises(ingest.EmptyFetchError):
        ingest.ingest_indicator(session, ind)
    assert ind.last_fetched_at is None
    assert _values(session, ind.id) == [(D1, 1.0)]


def test_bad_points_are_dropped_and_deleted(session, monkeypatch):
    monkeypatch.setitem(ingest.BAD_POINTS, "TEST", {D2: "test"})
    ind = ingest.sync_catalog(session, [SPEC])["TEST"]
    # Daha önce yazılmış hatalı nokta
    ingest.upsert_observations(session, ind.id, [(D2, 999.0)])
    monkeypatch.setitem(ingest.FETCHERS, "fake", lambda s, start: [(D1, 1.0), (D2, 999.0), (D3, 3.0)])
    ingest.ingest_indicator(session, ind, full=True)
    assert _values(session, ind.id) == [(D1, 1.0), (D3, 3.0)]


def test_drop_bad_points_ignores_other_codes():
    rows = [(D1, 1.0)]
    assert drop_bad_points("YOK", rows) == rows


def test_find_suspects_flags_spike_and_revert():
    days = pd.date_range("2020-01-01", periods=300, freq="D").date
    wiggle = (pd.Series(range(300)) % 2 * 0.5).to_numpy()  # normal günlerde küçük oynama
    values = pd.Series(100 + wiggle, index=days, dtype=float)
    values.iloc[200] = 130.0  # tek günlük saçma sıçrama, ertesi gün geri döner
    suspects = find_suspects(values)
    assert [s["date"] for s in suspects] == [days[200]]


@pytest.mark.parametrize("bad", [0.0, -5.0])
def test_find_suspects_ignores_non_positive(bad):
    days = pd.date_range("2020-01-01", periods=100, freq="D").date
    values = pd.Series(100.0, index=days)
    values.iloc[50] = bad
    find_suspects(values)  # log(<=0) hatası vermemeli


def test_upsert_compiles_for_postgresql():
    """Yayında PostgreSQL kullanılıyor; upsert ifadesinin o lehçede de üretilebildiğini doğrula."""
    from sqlalchemy.dialects import postgresql
    from sqlalchemy.dialects.postgresql import insert

    stmt = insert(Observation).values([{"indicator_id": 1, "date": D1, "value": 1.0}])
    stmt = stmt.on_conflict_do_update(index_elements=["indicator_id", "date"], set_={"value": stmt.excluded.value})
    sql = str(stmt.compile(dialect=postgresql.dialect()))
    assert "ON CONFLICT (indicator_id, date) DO UPDATE" in sql


@pytest.mark.parametrize("raw,expected", [
    ("postgres://u:p@h:5432/db", "postgresql+psycopg://u:p@h:5432/db"),
    ("postgresql://u:p@h/db", "postgresql+psycopg://u:p@h/db"),
    ("sqlite:///x.db", "sqlite:///x.db"),
])
def test_database_url_normalization(monkeypatch, raw, expected):
    from app import config
    monkeypatch.setenv("DATABASE_URL", raw)
    assert config.database_url() == expected


def test_source_change_wipes_old_observations(session):
    ind = ingest.sync_catalog(session, [SPEC])["TEST"]
    ingest.upsert_observations(session, ind.id, [(D1, 1.0), (D2, 2.0)])
    moved = IndicatorSpec("TEST", "Test", "borsa", "other", "SYM2", "puan", "")
    ingest.sync_catalog(session, [moved])
    assert _values(session, ind.id) == []
    assert ind.source == "other"


@pytest.mark.parametrize("hours_ago,full,expected", [
    (6, False, True),     # geçici hata: veri yeni, e-posta gerekmez
    (30, False, False),   # uzun süredir güncellenemiyor: gerçek sorun
    (None, False, False),  # hiç veri alınamadı
    (6, True, False),     # --full'da her hata önemli
])
def test_run_fails_only_when_data_is_stale(session_factory, monkeypatch, hours_ago, full, expected):
    sync = ingest.sync_catalog
    with session_factory() as s:
        ind = sync(s, [SPEC])["TEST"]
        if hours_ago is not None:
            now = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
            ind.last_fetched_at = now - dt.timedelta(hours=hours_ago)
        s.commit()

    def broken(symbol, start):
        raise RuntimeError("HTTP 403")

    monkeypatch.setitem(ingest.FETCHERS, "fake", broken)
    monkeypatch.setattr(ingest, "init_db", lambda: None)
    monkeypatch.setattr(ingest, "SessionLocal", session_factory)
    monkeypatch.setattr(ingest, "sync_catalog", lambda s: sync(s, [SPEC]))
    assert ingest.run(["TEST"], full=full) is expected
    with session_factory() as s:
        assert "403" in s.scalar(select(Indicator.last_error))


def test_series_without_backup_get_a_longer_limit():
    now = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
    two_days, ten_days = now - dt.timedelta(days=2), now - dt.timedelta(days=10)
    assert ingest.is_stale(Indicator(code="US10Y", last_fetched_at=two_days))
    assert not ingest.is_stale(Indicator(code="M2", last_fetched_at=two_days))
    assert ingest.is_stale(Indicator(code="M2", last_fetched_at=ten_days))
