"""Redis baglantisi, onbellek ve kuyruk."""
from __future__ import annotations

import json
from typing import Any

import redis as redis_kitapligi
from rq import Queue

from app.ayarlar import ayarlar

_havuz: redis_kitapligi.ConnectionPool | None = None


def redis_baglantisi() -> redis_kitapligi.Redis:
    global _havuz
    if _havuz is None:
        _havuz = redis_kitapligi.ConnectionPool.from_url(
            ayarlar().REDIS_URL,
            socket_connect_timeout=2,
            socket_timeout=2,
            health_check_interval=10,
        )
    return redis_kitapligi.Redis(connection_pool=_havuz)


def redis_saglikli_mi() -> bool:
    try:
        return bool(redis_baglantisi().ping())
    except Exception:
        return False


def kuyruk() -> Queue:
    return Queue("kkontrol", connection=redis_baglantisi(), default_timeout=600)


def is_ekle(fonksiyon: str, *args: Any, **kwargs: Any) -> str | None:
    """Kuyruga is ekler. Redis kapaliysa None doner (cagiran 503 verir)."""
    try:
        is_ = kuyruk().enqueue(fonksiyon, *args, **kwargs)
        return is_.id
    except Exception:
        return None


# --- Onbellek --------------------------------------------------------------
def onbellek_oku(anahtar: str) -> Any | None:
    try:
        ham = redis_baglantisi().get(anahtar)
    except Exception:
        return None
    if ham is None:
        return None
    try:
        return json.loads(ham)
    except (ValueError, TypeError):
        return None


def onbellek_yaz(anahtar: str, deger: Any, sure_sn: int | None = None) -> None:
    sure = ayarlar().ONBELLEK_SN if sure_sn is None else sure_sn
    try:
        redis_baglantisi().setex(anahtar, max(1, sure), json.dumps(deger, default=str))
    except Exception:
        pass


def onbellek_temizle(onek: str) -> None:
    try:
        r = redis_baglantisi()
        for anahtar in r.scan_iter(match=f"{onek}*", count=200):
            r.delete(anahtar)
    except Exception:
        pass
