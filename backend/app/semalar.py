"""Istek ve yanit semalari."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.modeller import IsDurum, Karar, PartiDurum, Rol


class HataYaniti(BaseModel):
    hata: str = Field(examples=["Kayit bulunamadi"])


# --- Kimlik ----------------------------------------------------------------
class KayitIstegi(BaseModel):
    kullanici_adi: str = Field(min_length=3, max_length=64)
    parola: str = Field(min_length=6, max_length=128)
    rol: Rol = Rol.hat_operatoru


class GirisIstegi(BaseModel):
    kullanici_adi: str
    parola: str


class TokenYaniti(BaseModel):
    token: str
    tur: str = "bearer"
    rol: Rol
    kullanici_adi: str


class KullaniciYaniti(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    kullanici_adi: str
    rol: Rol
    olusturuldu: datetime


class ApiAnahtariYaniti(BaseModel):
    kullanici_adi: str
    api_anahtari: str


# --- Hat / parti -----------------------------------------------------------
class HatIstegi(BaseModel):
    ad: str = Field(min_length=1, max_length=120)
    aciklama: str | None = None


class HatYaniti(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    ad: str
    aciklama: str | None
    olusturuldu: datetime


class PartiIstegi(BaseModel):
    hat_id: int
    kod: str = Field(min_length=1, max_length=120)


class PartiYaniti(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    hat_id: int
    kod: str
    durum: PartiDurum
    durdurma_nedeni: str | None
    acildi: datetime
    kapandi: datetime | None


# --- Model surumu ----------------------------------------------------------
class ModelSurumuYaniti(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    etiket: str
    aktif: bool
    notlar: str | None
    yuklendi: datetime


# --- Goruntu / sonuc -------------------------------------------------------
class GoruntuYaniti(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    parti_id: int
    dosya_adi: str
    icerik_turu: str
    boyut_bayt: int
    is_durumu: IsDurum
    is_hatasi: str | None
    yuklendi: datetime


class DuzeltmeYaniti(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    sonuc_id: int
    onceki_karar: Karar
    duzeltilmis_karar: Karar
    gerekce: str
    model_surumu_etiketi: str
    duzelten_id: int
    olusturuldu: datetime


class SonucYaniti(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    goruntu_id: int
    parti_id: int
    karar: Karar
    ham_karar: Karar
    guven: float
    karar_esigi: float
    model_surumu_etiketi: str
    onay_bekliyor: bool
    olusturuldu: datetime


class SonucDetayYaniti(SonucYaniti):
    duzeltmeler: list[DuzeltmeYaniti] = []


class DuzeltmeIstegi(BaseModel):
    """Gerekce zorunludur; bos ya da eksik ise 422 doner."""

    duzeltilmis_karar: Karar
    gerekce: str | None = None


class OnayIstegi(BaseModel):
    karar: Karar
    gerekce: str | None = None


# --- Bildirim / olay -------------------------------------------------------
class BildirimYaniti(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    tur: str
    baslik: str
    govde: str | None
    parti_id: int | None
    hat_id: int | None
    okundu: bool
    olusturuldu: datetime


class OlayYaniti(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    hat_id: int | None
    parti_id: int | None
    tur: str
    ayrinti: str | None
    olusturuldu: datetime


# --- Saglik ----------------------------------------------------------------
class SaglikYaniti(BaseModel):
    durum: str
    veritabani: str
    redis: str
    surum: str
