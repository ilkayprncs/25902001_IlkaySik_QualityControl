"""Yonerge 6: projeye ozgu acik kabul testleri (T1, T2, T3)."""
from __future__ import annotations

import io
import os
import uuid

import pytest

from conftest import baslik, goruntu_gonder, png_bayt, sonucu_bekle

VISION_MODU = os.getenv("VISION_MODU", "sahte")


@pytest.mark.skipif(VISION_MODU != "sahte", reason="T1 sahte modda calisir")
def test_T1_belirsiz_sonuc_onaya_duser(istemci, muhendis, operator, parti):
    """saglam__0.55.png -> karar 'belirsiz' ve onay listesinde gorunur."""
    yanit = goruntu_gonder(istemci, operator, parti["id"], "saglam__0.55.png")
    assert yanit.status_code == 202, yanit.text
    goruntu_id = yanit.json()["id"]

    sonuc = sonucu_bekle(istemci, muhendis, goruntu_id)
    assert sonuc["karar"] == "belirsiz"
    assert sonuc["ham_karar"] == "saglam"
    assert abs(sonuc["guven"] - 0.55) < 1e-6
    assert sonuc["onay_bekliyor"] is True

    liste = istemci.get(
        "/api/onay-listesi", params={"boyut": 100}, headers=baslik(muhendis)
    )
    assert liste.status_code == 200
    assert any(o["id"] == sonuc["id"] for o in liste.json()["ogeler"])


@pytest.mark.skipif(VISION_MODU != "sahte", reason="T2 sahte modda calisir")
def test_T2_duzeltme_yetki_ve_gerekce_ister(istemci, muhendis, operator, parti):
    """Operator duzeltemez (403); muhendis gerekcesiz duzeltemez (422)."""
    yanit = goruntu_gonder(istemci, operator, parti["id"], "hatali__0.93.png")
    assert yanit.status_code == 202
    sonuc = sonucu_bekle(istemci, muhendis, yanit.json()["id"])
    sonuc_id = sonuc["id"]

    operator_denemesi = istemci.post(
        f"/api/sonuclar/{sonuc_id}/duzeltmeler",
        json={"duzeltilmis_karar": "saglam", "gerekce": "operator denedi"},
        headers=baslik(operator),
    )
    assert operator_denemesi.status_code == 403, operator_denemesi.text
    assert "hata" in operator_denemesi.json()

    gerekcesiz = istemci.post(
        f"/api/sonuclar/{sonuc_id}/duzeltmeler",
        json={"duzeltilmis_karar": "saglam"},
        headers=baslik(muhendis),
    )
    assert gerekcesiz.status_code == 422, gerekcesiz.text

    bos_gerekce = istemci.post(
        f"/api/sonuclar/{sonuc_id}/duzeltmeler",
        json={"duzeltilmis_karar": "saglam", "gerekce": "   "},
        headers=baslik(muhendis),
    )
    assert bos_gerekce.status_code == 422

    # Sonuc degismedi.
    guncel = istemci.get(f"/api/sonuclar/{sonuc_id}", headers=baslik(muhendis)).json()
    assert guncel["karar"] == sonuc["karar"]
    assert guncel["duzeltmeler"] == []

    # Gerekceyle duzeltme gecer ve ayri kayit olarak eklenir.
    gecerli = istemci.post(
        f"/api/sonuclar/{sonuc_id}/duzeltmeler",
        json={"duzeltilmis_karar": "saglam", "gerekce": "gozle kontrol edildi, parca saglam"},
        headers=baslik(muhendis),
    )
    assert gecerli.status_code == 201, gecerli.text
    gecmis = istemci.get(f"/api/sonuclar/{sonuc_id}/gecmis", headers=baslik(muhendis)).json()
    assert gecmis["sonuc"]["karar"] == sonuc["karar"], "sonucun kendisi degismemeli"
    assert len(gecmis["duzeltmeler"]) == 1
    assert gecmis["duzeltmeler"][0]["duzeltilmis_karar"] == "saglam"


@pytest.mark.skipif(VISION_MODU != "gercek", reason="T3 yalnizca VISION_MODU=gercek ile")
def test_T3_gercek_goruntulerde_model_calisir(istemci, muhendis, operator, parti):
    """Veri setinin test bolumunden 20 goruntuden en az 17'si dogru siniflanir.

    Goruntuler TEST_GORUNTU_DIZINI altinda beklenir:
      <dizin>/saglam/*.jpeg ve <dizin>/hatali/*.jpeg
    """
    dizin = os.getenv("TEST_GORUNTU_DIZINI")
    if not dizin or not os.path.isdir(dizin):
        pytest.skip("TEST_GORUNTU_DIZINI tanimli degil")

    ornekler: list[tuple[str, str]] = []
    for etiket in ("saglam", "hatali"):
        alt = os.path.join(dizin, etiket)
        if not os.path.isdir(alt):
            continue
        for ad in sorted(os.listdir(alt))[:10]:
            ornekler.append((os.path.join(alt, ad), etiket))
    if len(ornekler) < 20:
        pytest.skip(f"en az 20 goruntu gerekli, bulunan: {len(ornekler)}")

    dogru = 0
    for yol, beklenen in ornekler[:20]:
        with open(yol, "rb") as dosya:
            icerik = dosya.read()
        ad = os.path.basename(yol)
        tur = "image/png" if ad.lower().endswith(".png") else "image/jpeg"
        yanit = istemci.post(
            f"/api/partiler/{parti['id']}/goruntuler",
            files={"dosya": (ad, io.BytesIO(icerik), tur)},
            headers=baslik(operator),
        )
        if yanit.status_code == 409:  # parti durduysa yeniden baslat
            istemci.post(
                f"/api/partiler/{parti['id']}/yeniden-baslat", headers=baslik(muhendis)
            )
            yanit = istemci.post(
                f"/api/partiler/{parti['id']}/goruntuler",
                files={"dosya": (ad, io.BytesIO(icerik), tur)},
                headers=baslik(operator),
            )
        assert yanit.status_code == 202, yanit.text
        sonuc = sonucu_bekle(istemci, muhendis, yanit.json()["id"], sure_sn=120)
        if sonuc["karar"] == beklenen:  # "belirsiz" yanlis sayilir
            dogru += 1

    assert dogru >= 17, f"20 goruntuden yalnizca {dogru} tanesi dogru"
