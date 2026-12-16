"""Yonerge 3 ve 5.2: ortak platform testleri (O02-O10, D03)."""
from __future__ import annotations

import os
import time
import uuid

import pytest

from conftest import baslik, goruntu_gonder, kullanici_olustur, sonucu_bekle

ONBELLEK_SN = int(os.getenv("ONBELLEK_SN", "60"))


def test_O02_saglik_ucu(istemci):
    yanit = istemci.get("/saglik")
    assert yanit.status_code == 200, yanit.text
    govde = yanit.json()
    assert set(govde) >= {"durum", "veritabani", "redis", "surum"}
    assert govde["veritabani"] == "ok"
    assert govde["redis"] == "ok"
    assert govde["surum"]


def test_O03_kimlik_dogrulama_ve_roller(istemci, operator, muhendis):
    tokensiz = istemci.get("/api/onay-listesi")
    assert tokensiz.status_code == 401

    yetkisiz = istemci.get("/api/onay-listesi", headers=baslik(operator))
    assert yetkisiz.status_code == 403

    yetkili = istemci.get("/api/onay-listesi", headers=baslik(muhendis))
    assert yetkili.status_code == 200


def test_O05_hata_bicimi_ve_durum_kodlari(istemci, muhendis):
    bozuk = istemci.post(
        "/api/hatlar",
        content=b'{"ad": "bozuk"',
        headers={**baslik(muhendis), "Content-Type": "application/json"},
    )
    assert bozuk.status_code == 400, bozuk.text
    assert list(bozuk.json()) == ["hata"]

    yok = istemci.get("/api/partiler/99999999", headers=baslik(muhendis))
    assert yok.status_code == 404
    assert list(yok.json()) == ["hata"]

    gecersiz = istemci.post("/api/hatlar", json={"ad": ""}, headers=baslik(muhendis))
    assert gecersiz.status_code == 422
    assert "hata" in gecersiz.json()


def test_O07_onbellek_basligi(istemci, muhendis):
    # Her calistirmada farkli bir suzgec kullanilir: sabit bir deger
    # kullanilsaydi onceki calistirmanin onbellegi ONBELLEK_SN boyunca
    # yasadigi icin ilk istek "HIT" donebilirdi.
    anahtar = {"hat_id": 900000 + int(time.time()) % 99999}  # bos ama gecerli bir suzgec
    birinci = istemci.get("/api/rapor", params=anahtar, headers=baslik(muhendis))
    assert birinci.status_code == 200
    assert birinci.headers.get("X-Cache") == "MISS", birinci.headers

    ikinci = istemci.get("/api/rapor", params=anahtar, headers=baslik(muhendis))
    assert ikinci.headers.get("X-Cache") == "HIT"

    if ONBELLEK_SN <= 15:
        time.sleep(ONBELLEK_SN + 2)
        ucuncu = istemci.get("/api/rapor", params=anahtar, headers=baslik(muhendis))
        assert ucuncu.headers.get("X-Cache") == "MISS"


def test_O10_api_belgesi(istemci):
    docs = istemci.get("/api/docs")
    assert docs.status_code == 200
    assert "swagger" in docs.text.lower() or "openapi" in docs.text.lower()

    sema = istemci.get("/api/openapi.json")
    assert sema.status_code == 200
    yollar = sema.json()["paths"]
    for yol in ("/saglik", "/api/giris", "/api/rapor", "/api/bildirimler"):
        assert yol in yollar, yol


def test_sayfalama(istemci, muhendis):
    yanit = istemci.get("/api/hatlar", params={"sayfa": 1, "boyut": 5}, headers=baslik(muhendis))
    assert yanit.status_code == 200
    govde = yanit.json()
    assert set(govde) >= {"toplam", "sayfa", "boyut", "ogeler"}
    assert len(govde["ogeler"]) <= 5

    asiri = istemci.get("/api/hatlar", params={"boyut": 500}, headers=baslik(muhendis))
    assert asiri.status_code == 422


def test_D03_giris_deneme_siniri(istemci):
    kullanici = kullanici_olustur(istemci, "hat_operatoru")
    kodlar = []
    for _ in range(6):
        yanit = istemci.post(
            "/api/giris",
            json={"kullanici_adi": kullanici["kullanici_adi"], "parola": "yanlis-parola"},
        )
        kodlar.append(yanit.status_code)
    assert kodlar[:5] == [401] * 5, kodlar
    assert kodlar[5] == 429, kodlar


def test_O08_kuyruk_ile_is_tamamlanir(istemci, muhendis, operator, parti):
    """Goruntu kuyruga girer ve worker isi tamamlayinca sonuc API'den gorunur."""
    yanit = goruntu_gonder(istemci, operator, parti["id"], "saglam__0.97.png")
    assert yanit.status_code == 202
    assert yanit.json()["is_durumu"] == "kuyrukta"
    sonuc = sonucu_bekle(istemci, muhendis, yanit.json()["id"])
    assert sonuc["karar"] == "saglam"


def test_arka_plan_vardiya_sonu_raporu(istemci, muhendis, operator, parti):
    yanit = goruntu_gonder(istemci, operator, parti["id"], "saglam__0.97.png")
    sonucu_bekle(istemci, muhendis, yanit.json()["id"])

    tetik = istemci.post(
        f"/api/partiler/{parti['id']}/vardiya-sonu", headers=baslik(muhendis)
    )
    assert tetik.status_code == 202, tetik.text

    bitis = time.time() + 30
    while time.time() < bitis:
        raporlar = istemci.get(
            f"/api/partiler/{parti['id']}/raporlar", headers=baslik(muhendis)
        ).json()
        if raporlar["toplam"] >= 1:
            icerik = raporlar["ogeler"][0]["icerik"]
            assert icerik["parti_id"] == parti["id"]
            assert icerik["toplam_muayene"] >= 1
            return
        time.sleep(0.5)
    pytest.fail("vardiya sonu raporu uretilmedi")


def test_duzeltmeler_csv_disa_aktarilir(istemci, muhendis, operator, parti):
    yanit = goruntu_gonder(istemci, operator, parti["id"], "hatali__0.97.png")
    sonuc = sonucu_bekle(istemci, muhendis, yanit.json()["id"])
    istemci.post(
        f"/api/sonuclar/{sonuc['id']}/duzeltmeler",
        json={"duzeltilmis_karar": "saglam", "gerekce": "yeniden incelendi"},
        headers=baslik(muhendis),
    )

    tetik = istemci.post("/api/duzeltmeler/disa-aktar", headers=baslik(muhendis))
    assert tetik.status_code == 202, tetik.text

    bitis = time.time() + 30
    while time.time() < bitis:
        liste = istemci.get("/api/disa-aktarimlar", headers=baslik(muhendis)).json()
        if liste["toplam"] >= 1:
            indir = istemci.get(
                liste["ogeler"][0]["indirme_yolu"], headers=baslik(muhendis)
            )
            assert indir.status_code == 200
            basliklar = indir.text.splitlines()[0]
            assert "goruntu_adi" in basliklar
            assert "model_karari" in basliklar
            assert "duzeltilmis_karar" in basliklar
            return
        time.sleep(0.5)
    pytest.fail("CSV disa aktarimi uretilmedi")


def test_rapor_icerigi(istemci, muhendis, operator, parti):
    yanit = goruntu_gonder(istemci, operator, parti["id"], "hatali__0.99.png")
    sonucu_bekle(istemci, muhendis, yanit.json()["id"])

    rapor = istemci.get(
        "/api/rapor", params={"parti_id": parti["id"]}, headers=baslik(muhendis)
    )
    assert rapor.status_code == 200
    govde = rapor.json()
    assert "partiler" in govde and "hatlar" in govde and "model_surumleri" in govde
    parti_satiri = next(p for p in govde["partiler"] if p["parti_id"] == parti["id"])
    assert parti_satiri["hatali"] >= 1
    assert parti_satiri["hata_orani"] > 0
    assert "belirsiz_orani" in parti_satiri
    for satir in govde["model_surumleri"]:
        assert "duzeltme_orani" in satir

def test_rapor_onbellek_suresi_sonra_guncellenir(istemci, muhendis, operator, parti):
    """Yeni hatali karar gelince, onbellek suresi gectikten sonra rapordaki
    hata orani guncellenir (Yonerge 5.1, modul 7).

    ONBELLEK_SN kisa degilse (final gunu 10 saniye ile calistirilir) test
    atlanir; uzun beklemek test suresini gereksiz uzatir.
    """
    if ONBELLEK_SN > 15:
        pytest.skip(f"ONBELLEK_SN={ONBELLEK_SN}; kisa onbellek ile calistirin")

    suzgec = {"parti_id": parti["id"]}

    ilk = goruntu_gonder(istemci, operator, parti["id"], "saglam__0.99.png")
    sonucu_bekle(istemci, muhendis, ilk.json()["id"])

    birinci = istemci.get("/api/rapor", params=suzgec, headers=baslik(muhendis))
    assert birinci.status_code == 200
    satir = next(s for s in birinci.json()["partiler"] if s["parti_id"] == parti["id"])
    onceki_oran = satir["hata_orani"]

    ikinci = goruntu_gonder(istemci, operator, parti["id"], "hatali__0.99.png")
    sonucu_bekle(istemci, muhendis, ikinci.json()["id"])

    # Onbellek daha dolmadi: rapor hala eski degeri verir.
    onbellekli = istemci.get("/api/rapor", params=suzgec, headers=baslik(muhendis))
    assert onbellekli.headers.get("X-Cache") == "HIT"

    time.sleep(ONBELLEK_SN + 2)

    yeni = istemci.get("/api/rapor", params=suzgec, headers=baslik(muhendis))
    assert yeni.headers.get("X-Cache") == "MISS"
    yeni_satir = next(s for s in yeni.json()["partiler"] if s["parti_id"] == parti["id"])
    assert yeni_satir["hatali"] >= 1
    assert yeni_satir["hata_orani"] > onceki_oran, (onceki_oran, yeni_satir)



def test_yapilandirma_ucu_modu_bildirir(istemci):
    """Arayuz sahte/gercek modu bu uctan ogrenir; gizli deger donmez."""
    yanit = istemci.get("/api/yapilandirma")
    assert yanit.status_code == 200, yanit.text
    govde = yanit.json()
    assert govde["vision_modu"] in {"sahte", "gercek"}
    assert set(govde) == {"vision_modu", "karar_esigi", "pencere", "hata_orani_esigi"}
