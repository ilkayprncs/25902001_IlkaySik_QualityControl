"""Uretim hatlari ve partiler."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.bagimliliklar import Sayfalama, mevcut_kullanici, rol_gerek, sayfalama, sayfali_yanit
from app.hatalar import hata
from app.modeller import (
    Bildirim, Hat, HatOlayi, Kullanici, Parti, PartiDurum, Rol,
)
from app.semalar import HatIstegi, HatYaniti, OlayYaniti, PartiIstegi, PartiYaniti
from app.vt import oturum_al

yonlendirici = APIRouter(prefix="/api", tags=["hat-parti"])

YAZMA_ROLLERI = (Rol.kalite_muhendisi, Rol.hat_operatoru)


# --- Hatlar ----------------------------------------------------------------
@yonlendirici.post("/hatlar", response_model=HatYaniti, status_code=201)
def hat_ekle(
    istek: HatIstegi,
    oturum: Session = Depends(oturum_al),
    _: Kullanici = Depends(rol_gerek(Rol.kalite_muhendisi)),
) -> Hat:
    if oturum.scalar(select(Hat).where(Hat.ad == istek.ad)) is not None:
        raise hata(409, "Bu adda bir hat zaten var")
    kayit = Hat(ad=istek.ad, aciklama=istek.aciklama)
    oturum.add(kayit)
    oturum.commit()
    oturum.refresh(kayit)
    return kayit


@yonlendirici.get("/hatlar", response_model=dict)
def hatlar(
    sayfalama_: Sayfalama = Depends(sayfalama),
    oturum: Session = Depends(oturum_al),
    _: Kullanici = Depends(mevcut_kullanici),
) -> dict:
    toplam = oturum.scalar(select(func.count()).select_from(Hat)) or 0
    kayitlar = oturum.scalars(
        select(Hat).order_by(Hat.id).offset(sayfalama_.atla).limit(sayfalama_.boyut)
    ).all()
    return sayfali_yanit(
        toplam, sayfalama_, [HatYaniti.model_validate(h).model_dump() for h in kayitlar]
    )


@yonlendirici.get("/hatlar/{hat_id}", response_model=HatYaniti)
def hat_getir(
    hat_id: int,
    oturum: Session = Depends(oturum_al),
    _: Kullanici = Depends(mevcut_kullanici),
) -> Hat:
    kayit = oturum.get(Hat, hat_id)
    if kayit is None:
        raise hata(404, "Hat bulunamadi")
    return kayit


# --- Partiler --------------------------------------------------------------
@yonlendirici.post("/partiler", response_model=PartiYaniti, status_code=201)
def parti_ac(
    istek: PartiIstegi,
    oturum: Session = Depends(oturum_al),
    _: Kullanici = Depends(rol_gerek(*YAZMA_ROLLERI)),
) -> Parti:
    """Fabrika yoneticisi parti acamaz (403)."""
    if oturum.get(Hat, istek.hat_id) is None:
        raise hata(404, "Hat bulunamadi")
    varsa = oturum.scalar(
        select(Parti).where(Parti.hat_id == istek.hat_id, Parti.kod == istek.kod)
    )
    if varsa is not None:
        raise hata(409, "Bu hatta ayni kodla bir parti zaten var")
    kayit = Parti(hat_id=istek.hat_id, kod=istek.kod)
    oturum.add(kayit)
    oturum.commit()
    oturum.refresh(kayit)
    oturum.add(HatOlayi(hat_id=kayit.hat_id, parti_id=kayit.id, tur="parti_acildi"))
    oturum.commit()
    return kayit


@yonlendirici.get("/partiler", response_model=dict)
def partiler(
    hat_id: int | None = Query(default=None),
    durum: PartiDurum | None = Query(default=None),
    sayfalama_: Sayfalama = Depends(sayfalama),
    oturum: Session = Depends(oturum_al),
    _: Kullanici = Depends(mevcut_kullanici),
) -> dict:
    kosullar = []
    if hat_id is not None:
        kosullar.append(Parti.hat_id == hat_id)
    if durum is not None:
        kosullar.append(Parti.durum == durum)
    toplam = oturum.scalar(select(func.count()).select_from(Parti).where(*kosullar)) or 0
    kayitlar = oturum.scalars(
        select(Parti).where(*kosullar).order_by(Parti.id)
        .offset(sayfalama_.atla).limit(sayfalama_.boyut)
    ).all()
    return sayfali_yanit(
        toplam, sayfalama_, [PartiYaniti.model_validate(p).model_dump() for p in kayitlar]
    )


@yonlendirici.get("/partiler/{parti_id}", response_model=PartiYaniti)
def parti_getir(
    parti_id: int,
    oturum: Session = Depends(oturum_al),
    _: Kullanici = Depends(mevcut_kullanici),
) -> Parti:
    kayit = oturum.get(Parti, parti_id)
    if kayit is None:
        raise hata(404, "Parti bulunamadi")
    return kayit


@yonlendirici.post("/partiler/{parti_id}/kapat", response_model=PartiYaniti)
def parti_kapat(
    parti_id: int,
    oturum: Session = Depends(oturum_al),
    _: Kullanici = Depends(rol_gerek(*YAZMA_ROLLERI)),
) -> Parti:
    kayit = oturum.scalar(select(Parti).where(Parti.id == parti_id).with_for_update())
    if kayit is None:
        raise hata(404, "Parti bulunamadi")
    if kayit.durum is PartiDurum.kapatildi:
        raise hata(409, "Parti zaten kapatilmis")
    kayit.durum = PartiDurum.kapatildi
    kayit.kapandi = datetime.now(timezone.utc)
    oturum.add(HatOlayi(hat_id=kayit.hat_id, parti_id=kayit.id, tur="parti_kapatildi"))
    oturum.commit()
    oturum.refresh(kayit)
    return kayit


@yonlendirici.post("/partiler/{parti_id}/yeniden-baslat", response_model=PartiYaniti)
def parti_yeniden_baslat(
    parti_id: int,
    oturum: Session = Depends(oturum_al),
    kullanici: Kullanici = Depends(rol_gerek(Rol.kalite_muhendisi)),
) -> Parti:
    """Durdurulan partiyi yalnizca kalite muhendisi yeniden baslatir (403)."""
    kayit = oturum.scalar(select(Parti).where(Parti.id == parti_id).with_for_update())
    if kayit is None:
        raise hata(404, "Parti bulunamadi")
    if kayit.durum is not PartiDurum.durduruldu:
        raise hata(409, f"Yalnizca durdurulmus parti yeniden baslatilir; durum: {kayit.durum.value}")
    kayit.durum = PartiDurum.acik
    kayit.durdurma_nedeni = None
    oturum.add(
        HatOlayi(
            hat_id=kayit.hat_id, parti_id=kayit.id, tur="parti_yeniden_baslatildi",
            ayrinti=f"kullanici={kullanici.kullanici_adi}",
        )
    )
    oturum.add(
        Bildirim(
            tur="parti_yeniden_baslatildi",
            baslik=f"Parti yeniden baslatildi: {kayit.kod}",
            parti_id=kayit.id, hat_id=kayit.hat_id,
        )
    )
    oturum.commit()
    oturum.refresh(kayit)
    return kayit


@yonlendirici.get("/olaylar", response_model=dict)
def olaylar(
    hat_id: int | None = Query(default=None),
    parti_id: int | None = Query(default=None),
    sayfalama_: Sayfalama = Depends(sayfalama),
    oturum: Session = Depends(oturum_al),
    _: Kullanici = Depends(mevcut_kullanici),
) -> dict:
    kosullar = []
    if hat_id is not None:
        kosullar.append(HatOlayi.hat_id == hat_id)
    if parti_id is not None:
        kosullar.append(HatOlayi.parti_id == parti_id)
    toplam = oturum.scalar(select(func.count()).select_from(HatOlayi).where(*kosullar)) or 0
    kayitlar = oturum.scalars(
        select(HatOlayi).where(*kosullar).order_by(HatOlayi.id.desc())
        .offset(sayfalama_.atla).limit(sayfalama_.boyut)
    ).all()
    return sayfali_yanit(
        toplam, sayfalama_, [OlayYaniti.model_validate(o).model_dump() for o in kayitlar]
    )
