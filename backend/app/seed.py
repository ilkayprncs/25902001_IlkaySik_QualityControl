"""Ornek veri yukleyen seed komutu: python -m app.seed"""
from __future__ import annotations

import sys

from sqlalchemy import select

from app.guvenlik import api_anahtari_uret, parola_ozetle
from app.modeller import Hat, Kullanici, Parti, Rol
from app.vt import OturumFabrikasi

ORNEK_KULLANICILAR = [
    ("operator", "operator123", Rol.hat_operatoru),
    ("muhendis", "muhendis123", Rol.kalite_muhendisi),
    ("yonetici", "yonetici123", Rol.fabrika_yoneticisi),
    ("kamera", "kamera123", Rol.hat_kamerasi),
]


def seed() -> None:
    oturum = OturumFabrikasi()
    try:
        for ad, parola, rol in ORNEK_KULLANICILAR:
            if oturum.scalar(select(Kullanici).where(Kullanici.kullanici_adi == ad)):
                continue
            oturum.add(
                Kullanici(
                    kullanici_adi=ad,
                    parola_ozeti=parola_ozetle(parola),
                    rol=rol,
                    api_anahtari=api_anahtari_uret() if rol is Rol.hat_kamerasi else None,
                )
            )
        oturum.commit()

        hat = oturum.scalar(select(Hat).where(Hat.ad == "Dokum Hatti 1"))
        if hat is None:
            hat = Hat(ad="Dokum Hatti 1", aciklama="Ornek dokum uretim hatti")
            oturum.add(hat)
            oturum.commit()
            oturum.refresh(hat)

        if not oturum.scalar(select(Parti).where(Parti.hat_id == hat.id, Parti.kod == "LOT-001")):
            oturum.add(Parti(hat_id=hat.id, kod="LOT-001"))
            oturum.commit()

        kamera = oturum.scalar(select(Kullanici).where(Kullanici.kullanici_adi == "kamera"))
        print("Ornek veri yuklendi.")
        print("  operator / operator123   (hat_operatoru)")
        print("  muhendis / muhendis123   (kalite_muhendisi)")
        print("  yonetici / yonetici123   (fabrika_yoneticisi)")
        print(f"  kamera API anahtari: {kamera.api_anahtari if kamera else '-'}")
    except Exception as hata:
        oturum.rollback()
        print(f"seed basarisiz: {hata}", file=sys.stderr)
        raise
    finally:
        oturum.close()


if __name__ == "__main__":
    seed()
