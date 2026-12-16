"""Model surumleri: yukleme ve izlenebilirlik."""
from __future__ import annotations

import os

from fastapi import APIRouter, Depends, File, Form, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ayarlar import ayarlar
from app.bagimliliklar import Sayfalama, mevcut_kullanici, rol_gerek, sayfalama, sayfali_yanit
from app.hatalar import hata
from app.modeller import HatOlayi, Kullanici, ModelSurumu, Rol
from app.semalar import ModelSurumuYaniti
from app.servisler.vision_istemcisi import VisionHatasi, model_dogrula
from app.vt import oturum_al

yonlendirici = APIRouter(prefix="/api", tags=["model-surumleri"])
ONNX_SIHIR = b"\x08"  # protobuf ilk alan etiketi (ir_version)


@yonlendirici.post("/model-surumleri", response_model=ModelSurumuYaniti, status_code=201)
async def model_surumu_yukle(
    dosya: UploadFile = File(..., description=".onnx, en fazla 200 MB"),
    etiket: str | None = Form(default=None),
    notlar: str | None = Form(default=None),
    oturum: Session = Depends(oturum_al),
    kullanici: Kullanici = Depends(rol_gerek(Rol.kalite_muhendisi)),
) -> ModelSurumu:
    """Yeni surum yuklenince onceki surum pasif olur.

    Eski sonuclar degismez; yalnizca yeni goruntuler yeni surumle degerlendirilir.
    """
    a = ayarlar()
    ad = dosya.filename or ""
    if os.path.splitext(ad)[1].lower() != ".onnx":
        raise hata(415, "Model dosyasi .onnx biciminde olmalidir")

    dizin = os.path.join(a.VERI_DIZINI, "modeller")
    os.makedirs(dizin, exist_ok=True)
    gercek_etiket = (etiket or os.path.splitext(os.path.basename(ad))[0]).strip()
    if not gercek_etiket:
        raise hata(422, "Etiket bos olamaz")
    if oturum.scalar(select(ModelSurumu).where(ModelSurumu.etiket == gercek_etiket)) is not None:
        raise hata(409, "Bu etiketle bir model surumu zaten var")

    yol = os.path.join(dizin, f"{gercek_etiket}.onnx")
    toplam = 0
    try:
        with open(yol, "wb") as hedef:
            while True:
                parca = await dosya.read(1024 * 512)
                if not parca:
                    break
                toplam += len(parca)
                if toplam > a.model_maks_bayt:
                    raise hata(413, f"Model dosyasi en fazla {a.MODEL_MAKS_MB} MB olabilir")
                hedef.write(parca)
    except Exception:
        if os.path.exists(yol):
            os.remove(yol)
        raise
    if toplam == 0:
        os.remove(yol)
        raise hata(422, "Model dosyasi bos")

    # Uzanti kontrolu yetmez: bozuk bir dosya aktif surum olursa butun
    # siniflandirmalar basarisiz olur. Vision servisine yukletilerek sinanir.
    try:
        gecerli, dogrulama_hatasi = model_dogrula(yol)
    except VisionHatasi as istisna:
        os.remove(yol)
        raise hata(503, f"Model dogrulanamadi: {istisna}") from istisna
    if not gecerli:
        os.remove(yol)
        raise hata(422, f"Gecerli bir ONNX modeli degil: {dogrulama_hatasi}")

    # Onceki aktif surumleri pasiflestir.
    for eski in oturum.scalars(select(ModelSurumu).where(ModelSurumu.aktif.is_(True))).all():
        eski.aktif = False

    kayit = ModelSurumu(etiket=gercek_etiket, dosya_yolu=yol, aktif=True, notlar=notlar)
    oturum.add(kayit)
    oturum.add(
        HatOlayi(
            tur="model_surumu_yuklendi",
            ayrinti=f"etiket={gercek_etiket} kullanici={kullanici.kullanici_adi}",
        )
    )
    oturum.commit()
    oturum.refresh(kayit)
    return kayit


@yonlendirici.get("/model-surumleri", response_model=dict)
def model_surumleri(
    sayfalama_: Sayfalama = Depends(sayfalama),
    oturum: Session = Depends(oturum_al),
    _: Kullanici = Depends(mevcut_kullanici),
) -> dict:
    toplam = oturum.scalar(select(func.count()).select_from(ModelSurumu)) or 0
    kayitlar = oturum.scalars(
        select(ModelSurumu).order_by(ModelSurumu.id.desc())
        .offset(sayfalama_.atla).limit(sayfalama_.boyut)
    ).all()
    return sayfali_yanit(
        toplam, sayfalama_, [ModelSurumuYaniti.model_validate(m).model_dump() for m in kayitlar]
    )


@yonlendirici.get("/model-surumleri/aktif", response_model=ModelSurumuYaniti)
def aktif_surum(
    oturum: Session = Depends(oturum_al),
    _: Kullanici = Depends(mevcut_kullanici),
) -> ModelSurumu:
    kayit = oturum.scalar(select(ModelSurumu).where(ModelSurumu.aktif.is_(True)))
    if kayit is None:
        raise hata(404, "Aktif model surumu yok")
    return kayit
