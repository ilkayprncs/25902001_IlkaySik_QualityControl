"""Saglik ucu: /saglik"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Response
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.ayarlar import ayarlar
from app.servisler.onbellek import redis_saglikli_mi
from app.servisler.surum import surum
from app.vt import oturum_al

yonlendirici = APIRouter(tags=["saglik"])


@yonlendirici.get("/saglik")
def saglik(yanit: Response, oturum: Session = Depends(oturum_al)) -> dict:
    """Redis ya da veritabani erisilemezse 503 doner."""
    try:
        oturum.execute(text("SELECT 1"))
        veritabani = "ok"
    except Exception:
        veritabani = "hata"
    redis_durumu = "ok" if redis_saglikli_mi() else "hata"
    tamam = veritabani == "ok" and redis_durumu == "ok"
    if not tamam:
        yanit.status_code = 503
    return {
        "durum": "ok" if tamam else "hata",
        "veritabani": veritabani,
        "redis": redis_durumu,
        "surum": surum(),
    }


@yonlendirici.get("/saglik/canli", include_in_schema=False)
def canli() -> dict:
    """Konteyner healthcheck'i icin canlilik ucu (bagimlilik denetlemez)."""
    return {"durum": "ok", "surum": surum()}


@yonlendirici.get("/api/yapilandirma", tags=["yapilandirma"])
def yapilandirma() -> dict:
    """Arayuzun davranisini ayarlara gore degistirebilmesi icin genel bilgiler.

    Gizli hicbir deger dondurmez; yalnizca is kurallarinin esikleri ve
    goruntu siniflandirma modu.
    """
    a = ayarlar()
    return {
        "vision_modu": a.VISION_MODU,
        "karar_esigi": a.KARAR_ESIGI,
        "pencere": a.PENCERE,
        "hata_orani_esigi": a.HATA_ORANI_ESIGI,
    }
