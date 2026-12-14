"""Tum ayarlar ortam degiskeninden okunur (gereksinim 3)."""
from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Ayarlar(BaseSettings):
    model_config = SettingsConfigDict(env_file=None, extra="ignore")

    # --- Veritabani / Redis ---
    POSTGRES_HOST: str = "postgres"
    POSTGRES_PORT: int = 5432
    POSTGRES_DB: str = "kkontrol"
    POSTGRES_USER: str = "kkontrol"
    POSTGRES_PASSWORD: str = "kkontrol"
    REDIS_URL: str = "redis://redis:6379/0"

    # --- Kimlik dogrulama ---
    JWT_GIZLI_ANAHTAR: str = "degistir-beni"
    JWT_ALGORITMA: str = "HS256"
    JWT_SURE_DK: int = 720

    # --- Is kurallari (yonerge 2.1) ---
    KARAR_ESIGI: float = 0.80
    PENCERE: int = 20
    HATA_ORANI_ESIGI: float = 0.10

    # --- Yukleme sinirlari ---
    GORUNTU_MAKS_MB: int = 5
    MODEL_MAKS_MB: int = 200
    GORUNTU_SAKLAMA_GUN: int = 30
    GORUNTU_SIHIRLI_BAYT_DENETIMI: bool = True

    # --- Onbellek / sayfalama ---
    ONBELLEK_SN: int = 60
    SAYFA_BOYUT_VARSAYILAN: int = 20
    SAYFA_BOYUT_MAKS: int = 100

    # --- Guvenlik ---
    GIRIS_DENEME_SINIRI: int = 5
    GIRIS_SINIR_PENCERE_SN: int = 60

    # --- Vision servisi ---
    VISION_URL: str = "http://vision:9000"
    VISION_MODU: str = "sahte"
    VISION_ZAMAN_ASIMI_SN: float = 30.0

    # --- Depolama / surum ---
    VERI_DIZINI: str = "/veri"
    SURUM: str = "bilinmiyor"  # calisan imajin commit SHA'si

    @property
    def veritabani_url(self) -> str:
        return (
            f"postgresql+psycopg://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}"
            f"@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )

    @property
    def goruntu_maks_bayt(self) -> int:
        return self.GORUNTU_MAKS_MB * 1024 * 1024

    @property
    def model_maks_bayt(self) -> int:
        return self.MODEL_MAKS_MB * 1024 * 1024


@lru_cache
def ayarlar() -> Ayarlar:
    return Ayarlar()
