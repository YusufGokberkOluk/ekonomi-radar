"""Veritabanı tabloları.

İki tablo var:
- indicators:   takip ettiğimiz her gösterge (S&P 500, BTC, ABD 10Y faizi...)
- observations: her göstergenin günlük değeri. (indicator_id, date) çifti benzersizdir,
                aynı gün tekrar çekilirse satır güncellenir, kopya oluşmaz.
"""

import datetime as dt

from sqlalchemy import Date, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


class Indicator(Base):
    __tablename__ = "indicators"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(128))
    category: Mapped[str] = mapped_column(String(32))
    source: Mapped[str] = mapped_column(String(32))
    source_symbol: Mapped[str] = mapped_column(String(64))
    unit: Mapped[str] = mapped_column(String(16))
    frequency: Mapped[str] = mapped_column(String(16), default="gunluk")
    description: Mapped[str] = mapped_column(Text, default="")
    last_fetched_at: Mapped[dt.datetime | None] = mapped_column(DateTime, nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)


class Summary(Base):
    """Yapay zekâ özetleri: veri tarihi başına bir tane (maliyet kontrolü)."""

    __tablename__ = "summaries"

    data_date: Mapped[dt.date] = mapped_column(Date, primary_key=True)
    text: Mapped[str] = mapped_column(Text)
    model: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[dt.datetime] = mapped_column(DateTime)


class OnchainStatus(Base):
    """İzlenen blokzincir adresinin son bilinen durumu (adres başına bir satır, JSON metni)."""

    __tablename__ = "onchain_status"

    address: Mapped[str] = mapped_column(String(64), primary_key=True)
    data: Mapped[str] = mapped_column(Text)
    fetched_at: Mapped[dt.datetime] = mapped_column(DateTime)


class NewsItem(Base):
    """Haber akışlarından (RSS/Atom) gelen başlıklar. Haberin tamamı değil: başlık,
    kısa özet, fotoğraf ve kaynağa bağlantı. `tags` haberde geçen göstergelerin kodları."""

    __tablename__ = "news_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    link: Mapped[str] = mapped_column(String(1000), unique=True)
    source: Mapped[str] = mapped_column(String(32), index=True)
    source_name: Mapped[str] = mapped_column(String(100))
    category: Mapped[str] = mapped_column(String(32))
    title: Mapped[str] = mapped_column(String(500))
    summary: Mapped[str] = mapped_column(Text, default="")
    image: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    published_at: Mapped[dt.datetime] = mapped_column(DateTime, index=True)
    fetched_at: Mapped[dt.datetime] = mapped_column(DateTime)
    tags: Mapped[str] = mapped_column(String(200), default="")


class Observation(Base):
    __tablename__ = "observations"

    indicator_id: Mapped[int] = mapped_column(
        ForeignKey("indicators.id", ondelete="CASCADE"), primary_key=True
    )
    date: Mapped[dt.date] = mapped_column(Date, primary_key=True)
    value: Mapped[float] = mapped_column(Float)
