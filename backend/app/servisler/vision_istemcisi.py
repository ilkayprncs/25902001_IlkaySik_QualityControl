"""Vision servisine (ayri konteyner) HTTP istemcisi."""
from __future__ import annotations

import httpx

from app.ayarlar import ayarlar


class VisionHatasi(RuntimeError):
    pass


def siniflandir(dosya_yolu: str, dosya_adi: str, model_yolu: str | None) -> dict:
    """Vision servisinden karar ve guven skoru ister.

    Donen sozluk: {"karar": "saglam|hatali", "guven": 0.93, "mod": "sahte|gercek"}
    """
    a = ayarlar()
    govde = {"dosya_yolu": dosya_yolu, "dosya_adi": dosya_adi, "model_yolu": model_yolu}
    try:
        yanit = httpx.post(
            f"{a.VISION_URL}/siniflandir", json=govde, timeout=a.VISION_ZAMAN_ASIMI_SN
        )
    except httpx.HTTPError as hata:  # pragma: no cover - ag hatasi
        raise VisionHatasi(f"vision servisine ulasilamadi: {hata}") from hata
    if yanit.status_code != 200:
        raise VisionHatasi(f"vision servisi {yanit.status_code}: {yanit.text[:200]}")
    return yanit.json()


def model_dogrula(model_yolu: str) -> tuple[bool, str | None]:
    """Vision servisine modeli yukletip gecerli olup olmadigini sorar.

    Doner: (gecerli_mi, hata_metni). Servise ulasilamazsa VisionHatasi.
    """
    a = ayarlar()
    try:
        yanit = httpx.post(
            f"{a.VISION_URL}/model-dogrula",
            json={"model_yolu": model_yolu},
            timeout=a.VISION_ZAMAN_ASIMI_SN,
        )
    except httpx.HTTPError as istisna:
        raise VisionHatasi(f"vision servisine ulasilamadi: {istisna}") from istisna
    if yanit.status_code != 200:
        return False, f"vision servisi {yanit.status_code}: {yanit.text[:200]}"
    govde = yanit.json()
    return bool(govde.get("gecerli")), govde.get("hata")


def vision_saglikli_mi() -> bool:
    try:
        yanit = httpx.get(f"{ayarlar().VISION_URL}/saglik", timeout=3.0)
        return yanit.status_code == 200
    except httpx.HTTPError:
        return False
