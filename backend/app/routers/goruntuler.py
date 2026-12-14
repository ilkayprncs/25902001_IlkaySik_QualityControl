"""Parca goruntulerinin yuklenmesi."""
from __future__ import annotations

import os

from fastapi import APIRouter, Depends, File, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ayarlar import ayarlar
from app.bagimliliklar import Sayfalama, mevcut_kullanici, rol_gerek, sayfalama, sayfali_yanit
from app.hatalar import hata
from app.modeller import Goruntu, IsDurum, Kullanici, Parti, PartiDurum, Rol
from app.semalar import GoruntuYaniti
from app.servisler.onbellek import is_ekle
from app.vt import oturum_al

yonlendirici = APIRouter(prefix="/api", tags=["goruntuler"])

IZINLI_TURLER = {"image/jpeg", "image/png"}
IZINLI_UZANTILAR = {".jpg", ".jpeg", ".png"}
JPEG_SIHIR = b"\xff\xd8\xff"
PNG_SIHIR = b"\x89PNG\r\n\x1a\n"

YUKLEME_ROLLERI = (Rol.hat_operatoru, Rol.hat_kamerasi, Rol.kalite_muhendisi)


def _tur_denetle(dosya_adi: str, icerik_turu: str | None, bas: bytes) -> str:
    """Tur uygun degilse 415 firlatir. Doner: normalize icerik turu."""
    uzanti = os.path.splitext(dosya_adi or "")[1].lower()
    if uzanti not in IZINLI_UZANTILAR:
        raise hata(415, "Yalnizca JPEG ya da PNG goruntu kabul edilir")
    if icerik_turu and icerik_turu.split(";")[0].strip().lower() not in IZINLI_TURLER:
        raise hata(415, "Yalnizca JPEG ya da PNG goruntu kabul edilir")
    if ayarlar().GORUNTU_SIHIRLI_BAYT_DENETIMI and not (
        bas.startswith(JPEG_SIHIR) or bas.startswith(PNG_SIHIR)
    ):
        raise hata(415, "Dosya icerigi JPEG ya da PNG degil")
    return "image/png" if uzanti == ".png" else "image/jpeg"


@yonlendirici.post("/partiler/{parti_id}/goruntuler", response_model=GoruntuYaniti, status_code=202)
async def goruntu_yukle(
    parti_id: int,
    dosya: UploadFile = File(..., description="JPEG ya da PNG, en fazla 5 MB"),
    oturum: Session = Depends(oturum_al),
    kullanici: Kullanici = Depends(rol_gerek(*YUKLEME_ROLLERI)),
) -> Goruntu:
    """Goruntuyu kaydeder ve siniflandirma isini kuyruga birakir.

    Durdurulmus ya da kapatilmis partiye yeni goruntu 409 doner.
    """
    a = ayarlar()
    parti = oturum.get(Parti, parti_id)
    if parti is None:
        raise hata(404, "Parti bulunamadi")
    if parti.durum is not PartiDurum.acik:
        raise hata(409, f"Parti {parti.durum.value}; yeni goruntu kabul edilmez")

    parcalar: list[bytes] = []
    toplam = 0
    while True:
        parca = await dosya.read(1024 * 256)
        if not parca:
            break
        toplam += len(parca)
        if toplam > a.goruntu_maks_bayt:
            raise hata(413, f"Goruntu en fazla {a.GORUNTU_MAKS_MB} MB olabilir")
        parcalar.append(parca)
    icerik = b"".join(parcalar)
    if not icerik:
        raise hata(422, "Dosya bos")

    icerik_turu = _tur_denetle(dosya.filename or "", dosya.content_type, icerik[:16])

    kayit = Goruntu(
        parti_id=parti.id,
        dosya_adi=os.path.basename(dosya.filename or "goruntu"),
        dosya_yolu="",
        icerik_turu=icerik_turu,
        boyut_bayt=toplam,
        is_durumu=IsDurum.kuyrukta,
        yukleyen_id=kullanici.id,
    )
    oturum.add(kayit)
    oturum.commit()
    oturum.refresh(kayit)

    dizin = os.path.join(a.VERI_DIZINI, "goruntuler", str(parti.id))
    os.makedirs(dizin, exist_ok=True)
    uzanti = os.path.splitext(kayit.dosya_adi)[1].lower()
    yol = os.path.join(dizin, f"{kayit.id}{uzanti}")
    with open(yol, "wb") as hedef:
        hedef.write(icerik)
    kayit.dosya_yolu = yol
    oturum.commit()

    if is_ekle("app.isler.goruntu_siniflandir", kayit.id) is None:
        raise hata(503, "Kuyruga ulasilamadi; goruntu kaydedildi, is daha sonra eklenmeli")
    oturum.refresh(kayit)
    return kayit


@yonlendirici.get("/goruntuler", response_model=dict)
def goruntuler(
    parti_id: int | None = Query(default=None),
    sayfalama_: Sayfalama = Depends(sayfalama),
    oturum: Session = Depends(oturum_al),
    _: Kullanici = Depends(mevcut_kullanici),
) -> dict:
    kosullar = [] if parti_id is None else [Goruntu.parti_id == parti_id]
    toplam = oturum.scalar(select(func.count()).select_from(Goruntu).where(*kosullar)) or 0
    kayitlar = oturum.scalars(
        select(Goruntu).where(*kosullar).order_by(Goruntu.id.desc())
        .offset(sayfalama_.atla).limit(sayfalama_.boyut)
    ).all()
    return sayfali_yanit(
        toplam, sayfalama_, [GoruntuYaniti.model_validate(g).model_dump() for g in kayitlar]
    )


@yonlendirici.get("/goruntuler/{goruntu_id}", response_model=GoruntuYaniti)
def goruntu_getir(
    goruntu_id: int,
    oturum: Session = Depends(oturum_al),
    _: Kullanici = Depends(mevcut_kullanici),
) -> Goruntu:
    kayit = oturum.get(Goruntu, goruntu_id)
    if kayit is None:
        raise hata(404, "Goruntu bulunamadi")
    return kayit


@yonlendirici.get("/goruntuler/{goruntu_id}/onizleme")
def goruntu_onizleme(
    goruntu_id: int,
    oturum: Session = Depends(oturum_al),
    _: Kullanici = Depends(mevcut_kullanici),
):
    kayit = oturum.get(Goruntu, goruntu_id)
    if kayit is None:
        raise hata(404, "Goruntu bulunamadi")
    if not kayit.onizleme_yolu or not os.path.exists(kayit.onizleme_yolu):
        raise hata(404, "Onizleme henuz uretilmedi")
    return FileResponse(kayit.onizleme_yolu, media_type="image/jpeg")
