"""Muayene sonuclari, onay listesi ve duzeltmeler."""
from __future__ import annotations

from fastapi import APIRouter, Body, Depends, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.bagimliliklar import Sayfalama, mevcut_kullanici, rol_gerek, sayfalama, sayfali_yanit
from app.hatalar import hata
from app.modeller import Duzeltme, Karar, Kullanici, MuayeneSonucu, Rol
from app.semalar import (
    DuzeltmeIstegi, DuzeltmeYaniti, SonucDetayYaniti, SonucYaniti,
)
from app.vt import oturum_al

yonlendirici = APIRouter(prefix="/api", tags=["sonuclar"])


@yonlendirici.get("/sonuclar", response_model=dict)
def sonuclar(
    parti_id: int | None = Query(default=None),
    karar: Karar | None = Query(default=None),
    onay_bekliyor: bool | None = Query(default=None),
    sayfalama_: Sayfalama = Depends(sayfalama),
    oturum: Session = Depends(oturum_al),
    _: Kullanici = Depends(mevcut_kullanici),
) -> dict:
    kosullar = []
    if parti_id is not None:
        kosullar.append(MuayeneSonucu.parti_id == parti_id)
    if karar is not None:
        kosullar.append(MuayeneSonucu.karar == karar)
    if onay_bekliyor is not None:
        kosullar.append(MuayeneSonucu.onay_bekliyor.is_(onay_bekliyor))
    toplam = oturum.scalar(select(func.count()).select_from(MuayeneSonucu).where(*kosullar)) or 0
    kayitlar = oturum.scalars(
        select(MuayeneSonucu).where(*kosullar).order_by(MuayeneSonucu.id.desc())
        .offset(sayfalama_.atla).limit(sayfalama_.boyut)
    ).all()
    return sayfali_yanit(
        toplam, sayfalama_, [SonucYaniti.model_validate(s).model_dump() for s in kayitlar]
    )


@yonlendirici.get("/onay-listesi", response_model=dict)
def onay_listesi(
    sayfalama_: Sayfalama = Depends(sayfalama),
    oturum: Session = Depends(oturum_al),
    _: Kullanici = Depends(rol_gerek(Rol.kalite_muhendisi, Rol.fabrika_yoneticisi)),
) -> dict:
    """Guven skoru esigin altinda kalan 'belirsiz' sonuclar."""
    kosul = MuayeneSonucu.onay_bekliyor.is_(True)
    toplam = oturum.scalar(select(func.count()).select_from(MuayeneSonucu).where(kosul)) or 0
    kayitlar = oturum.scalars(
        select(MuayeneSonucu).where(kosul).order_by(MuayeneSonucu.id.desc())
        .offset(sayfalama_.atla).limit(sayfalama_.boyut)
    ).all()
    ogeler = []
    for sonuc in kayitlar:
        veri = SonucYaniti.model_validate(sonuc).model_dump()
        veri["dosya_adi"] = sonuc.goruntu.dosya_adi if sonuc.goruntu else None
        ogeler.append(veri)
    return sayfali_yanit(toplam, sayfalama_, ogeler)


@yonlendirici.get("/sonuclar/{sonuc_id}", response_model=SonucDetayYaniti)
def sonuc_getir(
    sonuc_id: int,
    oturum: Session = Depends(oturum_al),
    _: Kullanici = Depends(mevcut_kullanici),
) -> MuayeneSonucu:
    kayit = oturum.get(MuayeneSonucu, sonuc_id)
    if kayit is None:
        raise hata(404, "Sonuc bulunamadi")
    return kayit


@yonlendirici.get("/sonuclar/{sonuc_id}/gecmis", response_model=dict)
def sonuc_gecmisi(
    sonuc_id: int,
    oturum: Session = Depends(oturum_al),
    _: Kullanici = Depends(mevcut_kullanici),
) -> dict:
    """Sonucun kendisi ve ona eklenen duzeltme kayitlari."""
    kayit = oturum.get(MuayeneSonucu, sonuc_id)
    if kayit is None:
        raise hata(404, "Sonuc bulunamadi")
    return {
        "sonuc": SonucYaniti.model_validate(kayit).model_dump(),
        "duzeltmeler": [
            DuzeltmeYaniti.model_validate(d).model_dump()
            for d in sorted(kayit.duzeltmeler, key=lambda d: d.id)
        ],
    }


# --- Sonuc degismezdir: dogrudan degistirme istegi 409 ----------------------
async def _degistirilemez(sonuc_id: int, oturum: Session) -> None:
    if oturum.get(MuayeneSonucu, sonuc_id) is None:
        raise hata(404, "Sonuc bulunamadi")
    raise hata(
        409,
        "Muayene sonucu degistirilemez; duzeltme icin "
        f"POST /api/sonuclar/{sonuc_id}/duzeltmeler kullanin",
    )


@yonlendirici.put("/sonuclar/{sonuc_id}", responses={409: {"description": "Sonuc degismezdir"}})
async def sonuc_degistir_put(
    sonuc_id: int, request: Request, oturum: Session = Depends(oturum_al),
    _: Kullanici = Depends(mevcut_kullanici),
) -> None:
    await _degistirilemez(sonuc_id, oturum)


@yonlendirici.patch("/sonuclar/{sonuc_id}", responses={409: {"description": "Sonuc degismezdir"}})
async def sonuc_degistir_patch(
    sonuc_id: int, request: Request, oturum: Session = Depends(oturum_al),
    _: Kullanici = Depends(mevcut_kullanici),
) -> None:
    await _degistirilemez(sonuc_id, oturum)


@yonlendirici.delete("/sonuclar/{sonuc_id}", responses={409: {"description": "Sonuc degismezdir"}})
async def sonuc_sil(
    sonuc_id: int, oturum: Session = Depends(oturum_al),
    _: Kullanici = Depends(mevcut_kullanici),
) -> None:
    await _degistirilemez(sonuc_id, oturum)


# --- Duzeltme --------------------------------------------------------------
@yonlendirici.post(
    "/sonuclar/{sonuc_id}/duzeltmeler", response_model=DuzeltmeYaniti, status_code=201
)
def duzeltme_ekle(
    sonuc_id: int,
    istek: DuzeltmeIstegi = Body(...),
    oturum: Session = Depends(oturum_al),
    kullanici: Kullanici = Depends(rol_gerek(Rol.kalite_muhendisi)),
) -> Duzeltme:
    """Duzeltmeyi yalnizca kalite muhendisi yapar (403); gerekce zorunlu (422)."""
    sonuc = oturum.get(MuayeneSonucu, sonuc_id)
    if sonuc is None:
        raise hata(404, "Sonuc bulunamadi")
    if istek.gerekce is None or not istek.gerekce.strip():
        raise hata(422, "Duzeltme icin gerekce yazmak zorunludur")
    if istek.duzeltilmis_karar is Karar.belirsiz:
        raise hata(422, "Duzeltilmis karar 'saglam' ya da 'hatali' olmalidir")

    kayit = Duzeltme(
        sonuc_id=sonuc.id,
        onceki_karar=sonuc.karar,
        duzeltilmis_karar=istek.duzeltilmis_karar,
        gerekce=istek.gerekce.strip(),
        model_surumu_etiketi=sonuc.model_surumu_etiketi,
        duzelten_id=kullanici.id,
    )
    oturum.add(kayit)
    # Sonucun kendisi degismez; yalnizca onay listesinden cikarilir.
    sonuc.onay_bekliyor = False
    oturum.commit()
    oturum.refresh(kayit)
    return kayit


@yonlendirici.get("/duzeltmeler", response_model=dict)
def duzeltmeler(
    sayfalama_: Sayfalama = Depends(sayfalama),
    oturum: Session = Depends(oturum_al),
    _: Kullanici = Depends(mevcut_kullanici),
) -> dict:
    toplam = oturum.scalar(select(func.count()).select_from(Duzeltme)) or 0
    kayitlar = oturum.scalars(
        select(Duzeltme).order_by(Duzeltme.id.desc())
        .offset(sayfalama_.atla).limit(sayfalama_.boyut)
    ).all()
    return sayfali_yanit(
        toplam, sayfalama_, [DuzeltmeYaniti.model_validate(d).model_dump() for d in kayitlar]
    )
