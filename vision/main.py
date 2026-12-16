"""Vision servisi: goruntu siniflandirma (ONNX Runtime, CPU).

VISION_MODU=sahte  -> karar ve guven dosya adindan okunur (orn. hatali__0.93.png)
VISION_MODU=gercek -> ONNX modeli CPU'da calistirilir
"""
from __future__ import annotations

import logging
import os
import re
import sys
import threading

import numpy as np
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

logging.basicConfig(stream=sys.stdout, level=logging.INFO,
                    format="%(asctime)s %(levelname)s vision %(message)s")
gunluk = logging.getLogger("vision")

MOD = os.getenv("VISION_MODU", "sahte").strip().lower()
GIRDI_BOYUTU = int(os.getenv("VISION_GIRDI_BOYUTU", "224"))
SINIF_SIRASI = os.getenv("VISION_SINIF_SIRASI", "hatali,saglam").split(",")
VARSAYILAN_MODEL = os.getenv("VISION_MODEL_YOLU", "/modeller/kalite.onnx")

uygulama = FastAPI(title="Vision Servisi", version="1.0.0")

_oturumlar: dict[str, object] = {}
_kilit = threading.Lock()

# ornek: hatali__0.93.png / saglam__0.55.jpg / hatali_0.93.png
_SAHTE_DESEN = re.compile(
    r"^(?P<karar>saglam|hatali|sağlam|hatalı|ok|def|defect|good)[_-]{1,2}(?P<guven>[01](?:[.,]\d+)?)",
    re.IGNORECASE,
)
_ESLEME = {
    "saglam": "saglam", "sağlam": "saglam", "ok": "saglam", "good": "saglam",
    "hatali": "hatali", "hatalı": "hatali", "def": "hatali", "defect": "hatali",
}


class SiniflandirmaIstegi(BaseModel):
    dosya_yolu: str
    dosya_adi: str
    model_yolu: str | None = None


class SiniflandirmaYaniti(BaseModel):
    karar: str
    guven: float
    mod: str
    model_surumu: str | None = None


class ModelDogrulamaIstegi(BaseModel):
    model_yolu: str


@uygulama.get("/saglik")
def saglik() -> dict:
    return {"durum": "ok", "mod": MOD, "girdi_boyutu": GIRDI_BOYUTU}


@uygulama.post("/model-dogrula")
def model_dogrula(istek: ModelDogrulamaIstegi) -> dict:
    """Yuklenen dosyanin gercekten yuklenebilir bir ONNX modeli oldugunu sinar.

    Uzanti kontrolu yetmez: bozuk ya da ONNX olmayan bir dosya aktif surum
    olursa tum siniflandirmalar 500 verir. Yukleme sirasinda burada yakalanir.
    """
    try:
        oturum = _oturum_al(istek.model_yolu)
    except HTTPException:
        raise
    except Exception as istisna:
        with _kilit:
            _oturumlar.pop(istek.model_yolu, None)
        return {"gecerli": False, "hata": str(istisna)[:300]}

    girdiler = oturum.get_inputs()
    if len(girdiler) != 1 or len(girdiler[0].shape) != 4:
        with _kilit:
            _oturumlar.pop(istek.model_yolu, None)
        return {"gecerli": False, "hata": "model tek bir NCHW girdi beklemiyor"}
    return {"gecerli": True, "hata": None}


def _sahte_karar(dosya_adi: str) -> tuple[str, float]:
    temel = os.path.basename(dosya_adi)
    eslesme = _SAHTE_DESEN.match(temel)
    if not eslesme:
        raise HTTPException(
            status_code=422,
            detail=(
                "sahte modda dosya adi 'karar__guven.uzanti' biciminde olmali "
                f"(orn. hatali__0.93.png); gelen: {temel}"
            ),
        )
    karar = _ESLEME[eslesme.group("karar").lower()]
    guven = float(eslesme.group("guven").replace(",", "."))
    return karar, max(0.0, min(1.0, guven))


def _oturum_al(model_yolu: str):
    import onnxruntime as ort

    with _kilit:
        oturum = _oturumlar.get(model_yolu)
        if oturum is None:
            if not os.path.exists(model_yolu):
                raise HTTPException(status_code=503, detail=f"model dosyasi yok: {model_yolu}")
            secenekler = ort.SessionOptions()
            secenekler.intra_op_num_threads = int(os.getenv("VISION_IS_PARCACIGI", "2"))
            oturum = ort.InferenceSession(
                model_yolu, sess_options=secenekler, providers=["CPUExecutionProvider"]
            )
            _oturumlar[model_yolu] = oturum
            gunluk.info("model yuklendi: %s", model_yolu)
        return oturum


def _goruntu_hazirla(dosya_yolu: str, girdi_sekli) -> np.ndarray:
    import cv2

    resim = cv2.imread(dosya_yolu, cv2.IMREAD_COLOR)
    if resim is None:
        raise HTTPException(status_code=422, detail=f"goruntu okunamadi: {dosya_yolu}")
    resim = cv2.cvtColor(resim, cv2.COLOR_BGR2RGB)
    resim = cv2.resize(resim, (GIRDI_BOYUTU, GIRDI_BOYUTU), interpolation=cv2.INTER_AREA)
    dizi = resim.astype(np.float32) / 255.0
    ortalama = np.array([0.485, 0.456, 0.406], dtype=np.float32)
    sapma = np.array([0.229, 0.224, 0.225], dtype=np.float32)
    dizi = (dizi - ortalama) / sapma
    # NCHW ya da NHWC: modelin bekledigi sekle gore
    if len(girdi_sekli) == 4 and girdi_sekli[1] in (3, "3"):
        dizi = np.transpose(dizi, (2, 0, 1))
    return np.expand_dims(dizi, axis=0).astype(np.float32)


def _yumusak_maks(x: np.ndarray) -> np.ndarray:
    x = x - np.max(x)
    ust = np.exp(x)
    return ust / np.sum(ust)


def _gercek_karar(dosya_yolu: str, model_yolu: str) -> tuple[str, float]:
    oturum = _oturum_al(model_yolu)
    girdi = oturum.get_inputs()[0]
    veri = _goruntu_hazirla(dosya_yolu, girdi.shape)
    cikti = oturum.run(None, {girdi.name: veri})[0]
    skorlar = np.array(cikti).reshape(-1).astype(np.float64)

    if skorlar.size == 1:
        # tek cikis: sigmoid -> ikinci sinif olasiligi
        olasilik = 1.0 / (1.0 + np.exp(-skorlar[0]))
        olasiliklar = np.array([1.0 - olasilik, olasilik])
    else:
        olasiliklar = skorlar if np.isclose(skorlar.sum(), 1.0) and (skorlar >= 0).all() \
            else _yumusak_maks(skorlar)

    indeks = int(np.argmax(olasiliklar))
    etiket = SINIF_SIRASI[indeks] if indeks < len(SINIF_SIRASI) else SINIF_SIRASI[-1]
    return _ESLEME.get(etiket.strip().lower(), etiket.strip().lower()), float(olasiliklar[indeks])


@uygulama.post("/siniflandir", response_model=SiniflandirmaYaniti)
def siniflandir(istek: SiniflandirmaIstegi) -> SiniflandirmaYaniti:
    if MOD == "sahte":
        karar, guven = _sahte_karar(istek.dosya_adi)
        return SiniflandirmaYaniti(karar=karar, guven=guven, mod="sahte")

    model_yolu = istek.model_yolu or VARSAYILAN_MODEL
    if not os.path.exists(istek.dosya_yolu):
        raise HTTPException(status_code=422, detail=f"goruntu dosyasi yok: {istek.dosya_yolu}")
    karar, guven = _gercek_karar(istek.dosya_yolu, model_yolu)
    return SiniflandirmaYaniti(
        karar=karar, guven=guven, mod="gercek", model_surumu=os.path.basename(model_yolu)
    )
