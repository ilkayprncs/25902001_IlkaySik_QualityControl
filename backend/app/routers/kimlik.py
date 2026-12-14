"""Kayit, giris ve kullanici uclari."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.bagimliliklar import Sayfalama, mevcut_kullanici, rol_gerek, sayfalama, sayfali_yanit
from app.guvenlik import (
    api_anahtari_uret, basarili_giris_sifirla, basarisiz_giris_say,
    giris_sinirinda_mi, parola_dogrula, parola_ozetle, token_uret,
)
from app.hatalar import hata
from app.modeller import Kullanici, Rol
from app.semalar import (
    ApiAnahtariYaniti, GirisIstegi, KayitIstegi, KullaniciYaniti, TokenYaniti,
)
from app.vt import oturum_al

yonlendirici = APIRouter(prefix="/api", tags=["kimlik"])


@yonlendirici.post("/kayit", response_model=KullaniciYaniti, status_code=201)
def kayit(istek: KayitIstegi, oturum: Session = Depends(oturum_al)) -> Kullanici:
    varsa = oturum.scalar(
        select(Kullanici).where(Kullanici.kullanici_adi == istek.kullanici_adi)
    )
    if varsa is not None:
        raise hata(409, "Bu kullanici adi zaten kayitli")
    kullanici = Kullanici(
        kullanici_adi=istek.kullanici_adi,
        parola_ozeti=parola_ozetle(istek.parola),
        rol=istek.rol,
        api_anahtari=api_anahtari_uret() if istek.rol is Rol.hat_kamerasi else None,
    )
    oturum.add(kullanici)
    oturum.commit()
    oturum.refresh(kullanici)
    return kullanici


@yonlendirici.post("/giris", response_model=TokenYaniti)
def giris(istek: GirisIstegi, oturum: Session = Depends(oturum_al)) -> TokenYaniti:
    """Ayni kullanici icin dakikada 5 hatali denemeden sonra 429 doner."""
    if giris_sinirinda_mi(istek.kullanici_adi):
        raise hata(429, "Cok fazla hatali giris denemesi; lutfen bir dakika bekleyin")

    kullanici = oturum.scalar(
        select(Kullanici).where(Kullanici.kullanici_adi == istek.kullanici_adi)
    )
    if kullanici is None or not parola_dogrula(istek.parola, kullanici.parola_ozeti):
        basarisiz_giris_say(istek.kullanici_adi)
        raise hata(401, "Kullanici adi ya da parola hatali")

    basarili_giris_sifirla(istek.kullanici_adi)
    return TokenYaniti(
        token=token_uret(kullanici.id, kullanici.rol.value),
        rol=kullanici.rol,
        kullanici_adi=kullanici.kullanici_adi,
    )


@yonlendirici.get("/ben", response_model=KullaniciYaniti)
def ben(kullanici: Kullanici = Depends(mevcut_kullanici)) -> Kullanici:
    return kullanici


@yonlendirici.get("/kullanicilar", response_model=dict)
def kullanicilar(
    sayfalama_: Sayfalama = Depends(sayfalama),
    oturum: Session = Depends(oturum_al),
    _: Kullanici = Depends(rol_gerek(Rol.kalite_muhendisi, Rol.fabrika_yoneticisi)),
) -> dict:
    toplam = len(oturum.scalars(select(Kullanici.id)).all())
    kayitlar = oturum.scalars(
        select(Kullanici).order_by(Kullanici.id).offset(sayfalama_.atla).limit(sayfalama_.boyut)
    ).all()
    return sayfali_yanit(
        toplam, sayfalama_, [KullaniciYaniti.model_validate(k).model_dump() for k in kayitlar]
    )


@yonlendirici.post("/kullanicilar/{kullanici_id}/api-anahtari", response_model=ApiAnahtariYaniti)
def api_anahtari_ver(
    kullanici_id: int,
    oturum: Session = Depends(oturum_al),
    _: Kullanici = Depends(rol_gerek(Rol.kalite_muhendisi)),
) -> ApiAnahtariYaniti:
    """Hat kamerasi icin API anahtari uretir."""
    kullanici = oturum.get(Kullanici, kullanici_id)
    if kullanici is None:
        raise hata(404, "Kullanici bulunamadi")
    if kullanici.rol is not Rol.hat_kamerasi:
        raise hata(422, "API anahtari yalnizca hat kamerasi rolune verilir")
    kullanici.api_anahtari = api_anahtari_uret()
    oturum.commit()
    return ApiAnahtariYaniti(
        kullanici_adi=kullanici.kullanici_adi, api_anahtari=kullanici.api_anahtari
    )
