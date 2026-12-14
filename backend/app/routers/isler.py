"""Arka plan islerinin tetiklenmesi ve ciktilari."""
from __future__ import annotations

import json
import os

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.bagimliliklar import Sayfalama, mevcut_kullanici, rol_gerek, sayfalama, sayfali_yanit
from app.hatalar import hata
from app.modeller import DisaAktarim, Kullanici, Parti, PartiRaporu, Rol
from app.servisler.onbellek import is_ekle
from app.vt import oturum_al

yonlendirici = APIRouter(prefix="/api", tags=["isler"])


@yonlendirici.post("/partiler/{parti_id}/vardiya-sonu", status_code=202)
def vardiya_sonu(
    parti_id: int,
    oturum: Session = Depends(oturum_al),
    _: Kullanici = Depends(rol_gerek(Rol.kalite_muhendisi, Rol.hat_operatoru)),
) -> dict:
    """Vardiya sonu parti raporunu kuyruga birakir."""
    if oturum.get(Parti, parti_id) is None:
        raise hata(404, "Parti bulunamadi")
    is_id = is_ekle("app.isler.parti_raporu_uret", parti_id)
    if is_id is None:
        raise hata(503, "Kuyruga ulasilamadi")
    return {"durum": "kuyruga_alindi", "is_id": is_id, "parti_id": parti_id}


@yonlendirici.get("/partiler/{parti_id}/raporlar", response_model=dict)
def parti_raporlari(
    parti_id: int,
    sayfalama_: Sayfalama = Depends(sayfalama),
    oturum: Session = Depends(oturum_al),
    _: Kullanici = Depends(mevcut_kullanici),
) -> dict:
    if oturum.get(Parti, parti_id) is None:
        raise hata(404, "Parti bulunamadi")
    kosul = PartiRaporu.parti_id == parti_id
    toplam = oturum.scalar(select(func.count()).select_from(PartiRaporu).where(kosul)) or 0
    kayitlar = oturum.scalars(
        select(PartiRaporu).where(kosul).order_by(PartiRaporu.id.desc())
        .offset(sayfalama_.atla).limit(sayfalama_.boyut)
    ).all()
    ogeler = [
        {"id": r.id, "parti_id": r.parti_id, "olusturuldu": r.olusturuldu.isoformat(),
         "icerik": json.loads(r.icerik)}
        for r in kayitlar
    ]
    return sayfali_yanit(toplam, sayfalama_, ogeler)


@yonlendirici.post("/duzeltmeler/disa-aktar", status_code=202)
def duzeltme_disa_aktar(
    _: Kullanici = Depends(rol_gerek(Rol.kalite_muhendisi, Rol.fabrika_yoneticisi)),
) -> dict:
    """Muhendis duzeltmelerini CSV olarak disa aktarma isini kuyruga birakir."""
    is_id = is_ekle("app.isler.duzeltmeleri_disa_aktar")
    if is_id is None:
        raise hata(503, "Kuyruga ulasilamadi")
    return {"durum": "kuyruga_alindi", "is_id": is_id}


@yonlendirici.get("/disa-aktarimlar", response_model=dict)
def disa_aktarimlar(
    sayfalama_: Sayfalama = Depends(sayfalama),
    oturum: Session = Depends(oturum_al),
    _: Kullanici = Depends(mevcut_kullanici),
) -> dict:
    toplam = oturum.scalar(select(func.count()).select_from(DisaAktarim)) or 0
    kayitlar = oturum.scalars(
        select(DisaAktarim).order_by(DisaAktarim.id.desc())
        .offset(sayfalama_.atla).limit(sayfalama_.boyut)
    ).all()
    ogeler = [
        {"id": d.id, "tur": d.tur, "dosya_adi": os.path.basename(d.dosya_yolu),
         "satir_sayisi": d.satir_sayisi, "olusturuldu": d.olusturuldu.isoformat(),
         "indirme_yolu": f"/api/disa-aktarimlar/{d.id}/indir"}
        for d in kayitlar
    ]
    return sayfali_yanit(toplam, sayfalama_, ogeler)


@yonlendirici.get("/disa-aktarimlar/{aktarim_id}/indir")
def disa_aktarim_indir(
    aktarim_id: int,
    oturum: Session = Depends(oturum_al),
    _: Kullanici = Depends(mevcut_kullanici),
):
    kayit = oturum.get(DisaAktarim, aktarim_id)
    if kayit is None:
        raise hata(404, "Disa aktarim bulunamadi")
    if not os.path.exists(kayit.dosya_yolu):
        raise hata(404, "Disa aktarim dosyasi bulunamadi")
    return FileResponse(
        kayit.dosya_yolu, media_type="text/csv",
        filename=os.path.basename(kayit.dosya_yolu),
    )


@yonlendirici.post("/bakim/eski-goruntuleri-sil", status_code=202)
def eski_goruntuleri_sil(
    _: Kullanici = Depends(rol_gerek(Rol.kalite_muhendisi)),
) -> dict:
    """Saklama suresi (GORUNTU_SAKLAMA_GUN) dolan goruntu dosyalarini siler."""
    is_id = is_ekle("app.isler.eski_goruntuleri_sil")
    if is_id is None:
        raise hata(503, "Kuyruga ulasilamadi")
    return {"durum": "kuyruga_alindi", "is_id": is_id}
