from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import database_url


class Base(DeclarativeBase):
    pass


def make_engine(url: str | None = None) -> Engine:
    return create_engine(url or database_url())


engine = make_engine()
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def init_db(eng: Engine | None = None) -> None:
    """Tabloları yoksa oluştur."""
    from . import models  # noqa: F401  (modeller Base'e kaydolsun diye)

    Base.metadata.create_all(eng or engine)
