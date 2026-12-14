"""Kimlik dogrulama, yetki ve sayfalama bagimliliklari."""
from __future__ import annotations

from dataclasses import dataclass

from fastapi import Depends, Header, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ayarlar import ayarlar
from app.hatalar import hata
from app.modeller import Kullanici, Rol
from app.guvenlik import token_coz
from app.vt import oturum_al


def mevcut_kullanici(
    request: Request,
    oturum: Session = Depends(oturum_al),
    authorization: str | None = Header(default=None),
    x_api_anahtari: str | None = Header(default=None, alias="X-API-Anahtari"),
) -> Kullanici:
    """JWT ya da hat kamerasi API anahtari ile kimlik dogrular."""
    if x_api_anahtari:
        kullanici = oturum.scalar(
            select(Kullanici).where(Kullanici.api_anahtari == x_api_anahtari)
        )
        if kullanici is None:
            raise hata(401, "API anahtari gecersiz")
        return kullanici

    if not authorization or not authorization.lower().startswith("bearer "):
        raise hata(401, "Token gerekli")
    veri = token_coz(authorization.split(" ", 1)[1].strip())
    if veri is None:
        raise hata(401, "Token gecersiz ya da suresi dolmus")
    kullanici = oturum.get(Kullanici, int(veri.get("sub", 0)))
    if kullanici is None:
        raise hata(401, "Kullanici bulunamadi")
    return kullanici


def rol_gerek(*roller: Rol):
    """Belirtilen rollerden biri degilse 403 doner."""

    def denetle(kullanici: Kullanici = Depends(mevcut_kullanici)) -> Kullanici:
        if kullanici.rol not in roller:
            raise hata(
                403,
                "Bu islem icin yetkiniz yok; gereken rol: "
                + ", ".join(r.value for r in roller),
            )
        return kullanici

    return denetle


@dataclass
class Sayfalama:
    sayfa: int
    boyut: int

    @property
    def atla(self) -> int:
        return (self.sayfa - 1) * self.boyut


def sayfalama(
    sayfa: int = Query(default=1, ge=1, description="1'den baslar"),
    boyut: int | None = Query(default=None, ge=1, description="En fazla 100"),
) -> Sayfalama:
    a = ayarlar()
    gercek_boyut = a.SAYFA_BOYUT_VARSAYILAN if boyut is None else boyut
    if gercek_boyut > a.SAYFA_BOYUT_MAKS:
        raise hata(422, f"boyut en fazla {a.SAYFA_BOYUT_MAKS} olabilir")
    return Sayfalama(sayfa=sayfa, boyut=gercek_boyut)


def sayfali_yanit(toplam: int, sayfalama_: Sayfalama, ogeler: list) -> dict:
    return {
        "toplam": toplam,
        "sayfa": sayfalama_.sayfa,
        "boyut": sayfalama_.boyut,
        "ogeler": ogeler,
    }
