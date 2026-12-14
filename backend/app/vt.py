"""Veritabani oturumu."""
from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.ayarlar import ayarlar

motor = create_engine(
    ayarlar().veritabani_url,
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=10,
)
OturumFabrikasi = sessionmaker(bind=motor, autoflush=False, expire_on_commit=False)


class Temel(DeclarativeBase):
    pass


def oturum_al() -> Iterator[Session]:
    oturum = OturumFabrikasi()
    try:
        yield oturum
    finally:
        oturum.close()
