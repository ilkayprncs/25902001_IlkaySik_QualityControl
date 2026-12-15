"""Kabul testleri: calisan sisteme HTTP uzerinden gider.

Calistirma:  TEMEL_ADRES=http://localhost python -m pytest -q backend/tests
"""
from __future__ import annotations

import io
import os
import struct
import time
import uuid
import zlib

import httpx
import pytest

TEMEL_ADRES = os.getenv("TEMEL_ADRES", "http://localhost").rstrip("/")
BEKLEME_SN = float(os.getenv("TEST_IS_BEKLEME_SN", "30"))


def png_bayt(genislik: int = 8, yukseklik: int = 8, dolgu: int = 0) -> bytes:
    """Gecerli, kucuk bir PNG uretir (Pillow'a gerek yok)."""
    ham = b"".join(b"\x00" + bytes([dolgu, dolgu, dolgu]) * genislik for _ in range(yukseklik))

    def parca(tur: bytes, veri: bytes) -> bytes:
        govde = tur + veri
        return struct.pack(">I", len(veri)) + govde + struct.pack(">I", zlib.crc32(govde))

    return (
        b"\x89PNG\r\n\x1a\n"
        + parca(b"IHDR", struct.pack(">IIBBBBB", genislik, yukseklik, 8, 2, 0, 0, 0))
        + parca(b"IDAT", zlib.compress(ham))
        + parca(b"IEND", b"")
    )


@pytest.fixture(scope="session")
def istemci() -> httpx.Client:
    # Yerel HTTPS denemesinde sertifika kendi imzaladigimiz sertifikadir;
    # TEST_TLS_DOGRULA=0 ile dogrulama kapatilir. Gercek sunucuda
    # (Let's Encrypt) bu degisken verilmez ve dogrulama acik kalir.
    dogrula = os.getenv("TEST_TLS_DOGRULA", "1") not in ("0", "hayir", "false")
    with httpx.Client(base_url=TEMEL_ADRES, timeout=60.0, verify=dogrula) as c:
        yield c


def kullanici_olustur(istemci: httpx.Client, rol: str) -> dict:
    ad = f"{rol[:6]}-{uuid.uuid4().hex[:8]}"
    parola = "Parola123!"
    yanit = istemci.post(
        "/api/kayit", json={"kullanici_adi": ad, "parola": parola, "rol": rol}
    )
    assert yanit.status_code == 201, yanit.text
    giris = istemci.post("/api/giris", json={"kullanici_adi": ad, "parola": parola})
    assert giris.status_code == 200, giris.text
    return {"kullanici_adi": ad, "parola": parola, "token": giris.json()["token"], "rol": rol}


def baslik(kullanici: dict) -> dict:
    return {"Authorization": f"Bearer {kullanici['token']}"}


@pytest.fixture(scope="session")
def muhendis(istemci) -> dict:
    return kullanici_olustur(istemci, "kalite_muhendisi")


@pytest.fixture(scope="session")
def operator(istemci) -> dict:
    return kullanici_olustur(istemci, "hat_operatoru")


@pytest.fixture(scope="session")
def yonetici(istemci) -> dict:
    return kullanici_olustur(istemci, "fabrika_yoneticisi")


@pytest.fixture
def hat(istemci, muhendis) -> dict:
    yanit = istemci.post(
        "/api/hatlar",
        json={"ad": f"Hat-{uuid.uuid4().hex[:8]}", "aciklama": "test"},
        headers=baslik(muhendis),
    )
    assert yanit.status_code == 201, yanit.text
    return yanit.json()


@pytest.fixture
def parti(istemci, muhendis, hat) -> dict:
    yanit = istemci.post(
        "/api/partiler",
        json={"hat_id": hat["id"], "kod": f"LOT-{uuid.uuid4().hex[:6]}"},
        headers=baslik(muhendis),
    )
    assert yanit.status_code == 201, yanit.text
    return yanit.json()


def goruntu_gonder(istemci, kullanici, parti_id: int, dosya_adi: str) -> httpx.Response:
    tur = "image/png" if dosya_adi.lower().endswith(".png") else "image/jpeg"
    return istemci.post(
        f"/api/partiler/{parti_id}/goruntuler",
        files={"dosya": (dosya_adi, io.BytesIO(png_bayt()), tur)},
        headers=baslik(kullanici),
    )


def sonucu_bekle(istemci, kullanici, goruntu_id: int, sure_sn: float | None = None) -> dict:
    """Arka plan isi bitene kadar bekler ve sonucu doner."""
    bitis = time.time() + (BEKLEME_SN if sure_sn is None else sure_sn)
    while time.time() < bitis:
        yanit = istemci.get(f"/api/goruntuler/{goruntu_id}", headers=baslik(kullanici))
        if yanit.status_code == 200 and yanit.json()["is_durumu"] == "tamamlandi":
            sonuclar = istemci.get(
                "/api/sonuclar", params={"boyut": 100}, headers=baslik(kullanici)
            ).json()["ogeler"]
            for sonuc in sonuclar:
                if sonuc["goruntu_id"] == goruntu_id:
                    return sonuc
        time.sleep(0.5)
    raise AssertionError(f"goruntu {goruntu_id} icin sonuc uretilmedi")
