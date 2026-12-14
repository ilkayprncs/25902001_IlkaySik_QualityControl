"""Parola ozeti, JWT ve giris deneme siniri."""
from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from app.ayarlar import ayarlar


def parola_ozetle(parola: str) -> str:
    """bcrypt ile hash'ler ($2b$...). 72 bayt sinirina gore kirpilir."""
    return bcrypt.hashpw(parola.encode("utf-8")[:72], bcrypt.gensalt()).decode("utf-8")


def parola_dogrula(parola: str, ozet: str) -> bool:
    try:
        return bcrypt.checkpw(parola.encode("utf-8")[:72], ozet.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def api_anahtari_uret() -> str:
    return secrets.token_urlsafe(32)


def token_uret(kullanici_id: int, rol: str) -> str:
    a = ayarlar()
    simdi = datetime.now(timezone.utc)
    govde = {
        "sub": str(kullanici_id),
        "rol": rol,
        "iat": int(simdi.timestamp()),
        "exp": int((simdi + timedelta(minutes=a.JWT_SURE_DK)).timestamp()),
    }
    return jwt.encode(govde, a.JWT_GIZLI_ANAHTAR, algorithm=a.JWT_ALGORITMA)


def token_coz(token: str) -> dict | None:
    a = ayarlar()
    try:
        return jwt.decode(token, a.JWT_GIZLI_ANAHTAR, algorithms=[a.JWT_ALGORITMA])
    except jwt.PyJWTError:
        return None


# --- Giris deneme siniri (D03) ---------------------------------------------
# Redis varsa Redis'te, yoksa surec icinde sayilir; Redis kesintisinde
# giris yine calisir ve 500 dondurmez (D01).
_bellek_sayac: dict[str, list[float]] = {}


def _bellek_artir(anahtar: str, pencere_sn: int) -> int:
    import time

    simdi = time.time()
    kayitlar = [t for t in _bellek_sayac.get(anahtar, []) if simdi - t < pencere_sn]
    kayitlar.append(simdi)
    _bellek_sayac[anahtar] = kayitlar
    return len(kayitlar)


def _bellek_say(anahtar: str, pencere_sn: int) -> int:
    import time

    simdi = time.time()
    return len([t for t in _bellek_sayac.get(anahtar, []) if simdi - t < pencere_sn])


def giris_sinirinda_mi(kullanici_adi: str) -> bool:
    """Sinir asildiysa True; sayac artirilmaz (sadece okur)."""
    from app.servisler.onbellek import redis_baglantisi

    a = ayarlar()
    anahtar = f"giris:deneme:{kullanici_adi.lower()}"
    try:
        r = redis_baglantisi()
        deger = r.get(anahtar)
        sayi = int(deger) if deger else 0
    except Exception:
        sayi = _bellek_say(anahtar, a.GIRIS_SINIR_PENCERE_SN)
    return sayi >= a.GIRIS_DENEME_SINIRI


def basarisiz_giris_say(kullanici_adi: str) -> int:
    from app.servisler.onbellek import redis_baglantisi

    a = ayarlar()
    anahtar = f"giris:deneme:{kullanici_adi.lower()}"
    try:
        r = redis_baglantisi()
        boru = r.pipeline()
        boru.incr(anahtar)
        boru.expire(anahtar, a.GIRIS_SINIR_PENCERE_SN, nx=True)
        sonuc = boru.execute()
        return int(sonuc[0])
    except Exception:
        return _bellek_artir(anahtar, a.GIRIS_SINIR_PENCERE_SN)


def basarili_giris_sifirla(kullanici_adi: str) -> None:
    from app.servisler.onbellek import redis_baglantisi

    anahtar = f"giris:deneme:{kullanici_adi.lower()}"
    try:
        redis_baglantisi().delete(anahtar)
    except Exception:
        _bellek_sayac.pop(anahtar, None)
