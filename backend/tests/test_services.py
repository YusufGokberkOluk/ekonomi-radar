"""Önbellek: tek hesaplama, eski sonucu hemen gösterme, arka planda yenileme."""

import datetime as dt
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import ingest, services
from app.db import init_db
from app.indicators import IndicatorSpec

SPEC = IndicatorSpec("X", "X", "borsa", "fake", "x", "puan", "")


@pytest.fixture
def sessions(tmp_path):
    """Dosyada SQLite: iş parçacıkları yayındaki gibi ayrı bağlantı kullansın."""
    engine = create_engine(f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    init_db(engine)
    services.clear_cache()
    make = sessionmaker(bind=engine, expire_on_commit=False)
    write(make, 1, 100.0)
    yield make
    wait_until(lambda: not services._refreshing)
    services.clear_cache()
    engine.dispose()


def write(sessions, day, value):
    with sessions() as s:
        ind = ingest.sync_catalog(s, [SPEC])["X"]
        ingest.upsert_observations(s, ind.id, [(dt.date(2024, 1, day), value)])
        ind.last_fetched_at = dt.datetime(2024, 1, day)
        s.commit()


def last_value(sessions):
    with sessions() as s:
        return services.overview(s)[0]["last_value"]


def wait_until(condition):
    deadline = time.monotonic() + 5
    while not condition():
        assert time.monotonic() < deadline, "zaman aşımı"
        time.sleep(0.01)


@pytest.fixture
def slow_compute(monkeypatch):
    """Hesabı `gate` açılana kadar bekletir ve kaç kez çalıştığını sayar."""
    gate, runs, real = threading.Event(), [], services._compute

    def compute(engine):
        runs.append(1)
        assert gate.wait(5)
        return real(engine)

    monkeypatch.setattr(services, "_compute", compute)
    yield gate, runs
    gate.set()


def test_concurrent_first_requests_compute_once(sessions, slow_compute):
    gate, runs = slow_compute
    with ThreadPoolExecutor(5) as pool:
        futures = [pool.submit(last_value, sessions) for _ in range(5)]
        wait_until(lambda: runs)
        gate.set()
        assert [f.result() for f in futures] == [100.0] * 5
    assert len(runs) == 1


def test_old_result_is_served_while_new_one_is_prepared(sessions, slow_compute):
    gate, runs = slow_compute
    gate.set()
    assert last_value(sessions) == 100.0
    gate.clear()
    write(sessions, 2, 110.0)
    assert [last_value(sessions) for _ in range(3)] == [100.0] * 3  # beklemeden eski sonuç
    gate.set()
    wait_until(lambda: last_value(sessions) == 110.0)
    assert len(runs) == 2


def test_failed_refresh_keeps_old_result_and_retries(sessions, monkeypatch):
    assert last_value(sessions) == 100.0
    real = services._compute
    monkeypatch.setattr(services, "_compute", lambda engine: 1 / 0)
    write(sessions, 2, 110.0)
    assert last_value(sessions) == 100.0
    wait_until(lambda: not services._refreshing)
    monkeypatch.setattr(services, "_compute", real)
    wait_until(lambda: last_value(sessions) == 110.0)
