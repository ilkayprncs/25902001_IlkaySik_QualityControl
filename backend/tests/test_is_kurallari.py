"""Yonerge 2.1 ve 5.1: is kurallari ve kenar durumlari."""
from __future__ import annotations

import io
import uuid
from pathlib import Path

import pytest

from conftest import baslik, goruntu_gonder, png_bayt, sonucu_bekle


# --- Parti durdurma --------------------------------------------------------
def test_parti_hata_orani_asilinca_durur_ve_bildirim_uretir(
    istemci, muhendis, operator, parti
):
    """Pencerede hata orani esigi asinca parti 'durduruldu' olur."""
    # 9 saglam + 1 hatali -> 0.10, esige esit, DURMAZ
    for _ in range(9):
        yanit = goruntu_gonder(istemci, operator, parti["id"], "saglam__0.95.png")
        assert yanit.status_code == 202
        sonucu_bekle(istemci, muhendis, yanit.json()["id"])
    yanit = goruntu_gonder(istemci, operator, parti["id"], "hatali__0.95.png")
    sonucu_bekle(istemci, muhendis, yanit.json()["id"])
    durum = istemci.get(f"/api/partiler/{parti['id']}", headers=baslik(muhendis)).json()
    assert durum["durum"] == "acik", "oran esige esitken parti durmamali"

    # bir hatali daha -> 2/11 = 0.18 > 0.10, DURUR
    yanit = goruntu_gonder(istemci, operator, parti["id"], "hatali__0.99.png")
    assert yanit.status_code == 202
    sonucu_bekle(istemci, muhendis, yanit.json()["id"])

    durum = istemci.get(f"/api/partiler/{parti['id']}", headers=baslik(muhendis)).json()
    assert durum["durum"] == "durduruldu", durum
    assert durum["durdurma_nedeni"]

    bildirimler = istemci.get(
        "/api/bildirimler",
        params={"tur": "parti_durduruldu", "parti_id": parti["id"]},
        headers=baslik(muhendis),
    ).json()
    assert bildirimler["toplam"] >= 1, "parti durunca bildirim uretilmeli"


def test_belirsiz_kararlar_orana_girmez(istemci, muhendis, operator, parti):
    """Orana yalnizca 'saglam' ve 'hatali' kararlar girer."""
    for _ in range(5):
        yanit = goruntu_gonder(istemci, operator, parti["id"], "hatali__0.50.png")
        sonucu_bekle(istemci, muhendis, yanit.json()["id"])
    durum = istemci.get(f"/api/partiler/{parti['id']}", headers=baslik(muhendis)).json()
    assert durum["durum"] == "acik", "belirsiz kararlar partiyi durdurmamali"


def test_durdurulmus_partiye_goruntu_409(istemci, muhendis, operator, parti):
    yanit = goruntu_gonder(istemci, operator, parti["id"], "hatali__0.99.png")
    sonucu_bekle(istemci, muhendis, yanit.json()["id"])
    durum = istemci.get(f"/api/partiler/{parti['id']}", headers=baslik(muhendis)).json()
    assert durum["durum"] == "durduruldu"

    tekrar = goruntu_gonder(istemci, operator, parti["id"], "saglam__0.99.png")
    assert tekrar.status_code == 409, tekrar.text
    assert "hata" in tekrar.json()


def test_kapatilmis_partiye_goruntu_409(istemci, muhendis, operator, parti):
    kapat = istemci.post(f"/api/partiler/{parti['id']}/kapat", headers=baslik(muhendis))
    assert kapat.status_code == 200
    yanit = goruntu_gonder(istemci, operator, parti["id"], "saglam__0.99.png")
    assert yanit.status_code == 409


def test_durdurulan_partiyi_yalnizca_muhendis_yeniden_baslatir(
    istemci, muhendis, operator, parti
):
    yanit = goruntu_gonder(istemci, operator, parti["id"], "hatali__0.99.png")
    sonucu_bekle(istemci, muhendis, yanit.json()["id"])

    operator_denemesi = istemci.post(
        f"/api/partiler/{parti['id']}/yeniden-baslat", headers=baslik(operator)
    )
    assert operator_denemesi.status_code == 403, operator_denemesi.text

    muhendis_denemesi = istemci.post(
        f"/api/partiler/{parti['id']}/yeniden-baslat", headers=baslik(muhendis)
    )
    assert muhendis_denemesi.status_code == 200
    assert muhendis_denemesi.json()["durum"] == "acik"


def test_acik_partiyi_yeniden_baslatma_409(istemci, muhendis, parti):
    yanit = istemci.post(
        f"/api/partiler/{parti['id']}/yeniden-baslat", headers=baslik(muhendis)
    )
    assert yanit.status_code == 409


# --- Sonuc degismezligi ----------------------------------------------------
@pytest.mark.parametrize("yontem", ["put", "patch", "delete"])
def test_sonuc_dogrudan_degistirilemez_409(istemci, muhendis, operator, parti, yontem):
    yanit = goruntu_gonder(istemci, operator, parti["id"], "saglam__0.99.png")
    sonuc = sonucu_bekle(istemci, muhendis, yanit.json()["id"])
    cagri = getattr(istemci, yontem)
    istek = cagri(
        f"/api/sonuclar/{sonuc['id']}",
        headers=baslik(muhendis),
        **({"json": {"karar": "hatali"}} if yontem != "delete" else {}),
    )
    assert istek.status_code == 409, istek.text
    assert "hata" in istek.json()


# --- Yukleme denetimleri ---------------------------------------------------
def test_desteklenmeyen_tur_415(istemci, operator, parti):
    yanit = istemci.post(
        f"/api/partiler/{parti['id']}/goruntuler",
        files={"dosya": ("rapor.txt", io.BytesIO(b"merhaba"), "text/plain")},
        headers=baslik(operator),
    )
    assert yanit.status_code == 415, yanit.text


def test_buyuk_goruntu_413(istemci, operator, parti):
    buyuk = png_bayt() + b"\x00" * (6 * 1024 * 1024)
    yanit = istemci.post(
        f"/api/partiler/{parti['id']}/goruntuler",
        files={"dosya": ("saglam__0.99.png", io.BytesIO(buyuk), "image/png")},
        headers=baslik(operator),
    )
    assert yanit.status_code == 413, yanit.status_code


def test_model_dosyasi_onnx_degilse_415(istemci, muhendis):
    yanit = istemci.post(
        "/api/model-surumleri",
        files={"dosya": ("model.pt", io.BytesIO(b"\x08\x01"), "application/octet-stream")},
        data={"etiket": f"m-{uuid.uuid4().hex[:6]}"},
        headers=baslik(muhendis),
    )
    assert yanit.status_code == 415, yanit.text


def test_bozuk_onnx_dosyasi_422(istemci, muhendis):
    """Uzantisi .onnx olan ama yuklenemeyen dosya kabul edilmemelidir.

    Kabul edilseydi aktif surum olur ve butun siniflandirmalar 500 verirdi.
    """
    yanit = istemci.post(
        "/api/model-surumleri",
        files={"dosya": ("bozuk.onnx", io.BytesIO(b"\x08\x01model"), "application/octet-stream")},
        data={"etiket": f"bozuk-{uuid.uuid4().hex[:6]}"},
        headers=baslik(muhendis),
    )
    assert yanit.status_code == 422, yanit.text


def test_model_surumu_yuklenince_onceki_pasif_olur(istemci, muhendis):
    minik = (Path(__file__).parent / "veri" / "minik.onnx").read_bytes()
    etiketler = []
    for _ in range(2):
        etiket = f"surum-{uuid.uuid4().hex[:6]}"
        etiketler.append(etiket)
        yanit = istemci.post(
            "/api/model-surumleri",
            files={"dosya": (f"{etiket}.onnx", io.BytesIO(minik), "application/octet-stream")},
            data={"etiket": etiket},
            headers=baslik(muhendis),
        )
        assert yanit.status_code == 201, yanit.text

    liste = istemci.get(
        "/api/model-surumleri", params={"boyut": 100}, headers=baslik(muhendis)
    ).json()["ogeler"]
    aktifler = [m for m in liste if m["aktif"]]
    assert len(aktifler) == 1
    assert aktifler[0]["etiket"] == etiketler[-1]


# --- Roller ----------------------------------------------------------------
def test_fabrika_yoneticisi_goruntu_gonderemez_ve_parti_acamaz(
    istemci, yonetici, parti, hat
):
    goruntu = goruntu_gonder(istemci, yonetici, parti["id"], "saglam__0.99.png")
    assert goruntu.status_code == 403, goruntu.text

    parti_acma = istemci.post(
        "/api/partiler",
        json={"hat_id": hat["id"], "kod": f"LOT-{uuid.uuid4().hex[:6]}"},
        headers=baslik(yonetici),
    )
    assert parti_acma.status_code == 403, parti_acma.text


def test_hat_kamerasi_api_anahtariyla_goruntu_gonderir(istemci, muhendis, parti):
    from conftest import kullanici_olustur

    kamera = kullanici_olustur(istemci, "hat_kamerasi")
    kullanicilar = istemci.get(
        "/api/kullanicilar", params={"boyut": 100}, headers=baslik(muhendis)
    ).json()["ogeler"]
    kamera_id = next(k["id"] for k in kullanicilar if k["kullanici_adi"] == kamera["kullanici_adi"])
    anahtar = istemci.post(
        f"/api/kullanicilar/{kamera_id}/api-anahtari", headers=baslik(muhendis)
    )
    assert anahtar.status_code == 200, anahtar.text

    yanit = istemci.post(
        f"/api/partiler/{parti['id']}/goruntuler",
        files={"dosya": ("saglam__0.99.png", io.BytesIO(png_bayt()), "image/png")},
        headers={"X-API-Anahtari": anahtar.json()["api_anahtari"]},
    )
    assert yanit.status_code == 202, yanit.text
