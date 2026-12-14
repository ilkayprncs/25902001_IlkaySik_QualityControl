"""Arka plan islerinin urettigi bildirimler."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.bagimliliklar import Sayfalama, mevcut_kullanici, sayfalama, sayfali_yanit
from app.hatalar import hata
from app.modeller import Bildirim, Kullanici
from app.semalar import BildirimYaniti
from app.vt import oturum_al

yonlendirici = APIRouter(prefix="/api", tags=["bildirimler"])


@yonlendirici.get("/bildirimler", response_model=dict)
def bildirimler(
    tur: str | None = Query(default=None),
    parti_id: int | None = Query(default=None),
    okundu: bool | None = Query(default=None),
    sayfalama_: Sayfalama = Depends(sayfalama),
    oturum: Session = Depends(oturum_al),
    _: Kullanici = Depends(mevcut_kullanici),
) -> dict:
    kosullar = []
    if tur is not None:
        kosullar.append(Bildirim.tur == tur)
    if parti_id is not None:
        kosullar.append(Bildirim.parti_id == parti_id)
    if okundu is not None:
        kosullar.append(Bildirim.okundu.is_(okundu))
    toplam = oturum.scalar(select(func.count()).select_from(Bildirim).where(*kosullar)) or 0
    kayitlar = oturum.scalars(
        select(Bildirim).where(*kosullar).order_by(Bildirim.id.desc())
        .offset(sayfalama_.atla).limit(sayfalama_.boyut)
    ).all()
    return sayfali_yanit(
        toplam, sayfalama_, [BildirimYaniti.model_validate(b).model_dump() for b in kayitlar]
    )


@yonlendirici.post("/bildirimler/{bildirim_id}/okundu", response_model=BildirimYaniti)
def okundu_isaretle(
    bildirim_id: int,
    oturum: Session = Depends(oturum_al),
    _: Kullanici = Depends(mevcut_kullanici),
) -> Bildirim:
    kayit = oturum.get(Bildirim, bildirim_id)
    if kayit is None:
        raise hata(404, "Bildirim bulunamadi")
    kayit.okundu = True
    oturum.commit()
    oturum.refresh(kayit)
    return kayit
