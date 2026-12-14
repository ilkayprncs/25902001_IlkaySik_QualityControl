"""Veritabani tablolari."""
from __future__ import annotations

import enum
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean, CheckConstraint, DateTime, Enum, Float, ForeignKey, Index,
    Integer, String, Text, UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.vt import Temel


def simdi() -> datetime:
    return datetime.now(timezone.utc)


class Rol(str, enum.Enum):
    hat_operatoru = "hat_operatoru"
    kalite_muhendisi = "kalite_muhendisi"
    fabrika_yoneticisi = "fabrika_yoneticisi"
    hat_kamerasi = "hat_kamerasi"


class PartiDurum(str, enum.Enum):
    acik = "acik"
    durduruldu = "durduruldu"
    kapatildi = "kapatildi"


class Karar(str, enum.Enum):
    saglam = "saglam"
    hatali = "hatali"
    belirsiz = "belirsiz"


class IsDurum(str, enum.Enum):
    kuyrukta = "kuyrukta"
    tamamlandi = "tamamlandi"
    hata = "hata"


class Kullanici(Temel):
    __tablename__ = "kullanicilar"

    id: Mapped[int] = mapped_column(primary_key=True)
    kullanici_adi: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    parola_ozeti: Mapped[str] = mapped_column(String(255))
    rol: Mapped[Rol] = mapped_column(Enum(Rol, name="rol"), default=Rol.hat_operatoru)
    api_anahtari: Mapped[str | None] = mapped_column(String(128), unique=True, index=True, nullable=True)
    olusturuldu: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=simdi)


class Hat(Temel):
    __tablename__ = "hatlar"

    id: Mapped[int] = mapped_column(primary_key=True)
    ad: Mapped[str] = mapped_column(String(120), unique=True)
    aciklama: Mapped[str | None] = mapped_column(Text, nullable=True)
    olusturuldu: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=simdi)

    partiler: Mapped[list[Parti]] = relationship(back_populates="hat")


class Parti(Temel):
    __tablename__ = "partiler"

    id: Mapped[int] = mapped_column(primary_key=True)
    hat_id: Mapped[int] = mapped_column(ForeignKey("hatlar.id", ondelete="CASCADE"), index=True)
    kod: Mapped[str] = mapped_column(String(120))
    durum: Mapped[PartiDurum] = mapped_column(
        Enum(PartiDurum, name="parti_durum"), default=PartiDurum.acik, index=True
    )
    durdurma_nedeni: Mapped[str | None] = mapped_column(Text, nullable=True)
    acildi: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=simdi)
    kapandi: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    hat: Mapped[Hat] = relationship(back_populates="partiler")
    __table_args__ = (UniqueConstraint("hat_id", "kod", name="uq_parti_hat_kod"),)


class ModelSurumu(Temel):
    __tablename__ = "model_surumleri"

    id: Mapped[int] = mapped_column(primary_key=True)
    etiket: Mapped[str] = mapped_column(String(120), unique=True)
    dosya_yolu: Mapped[str] = mapped_column(String(500))
    aktif: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    notlar: Mapped[str | None] = mapped_column(Text, nullable=True)
    yuklendi: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=simdi)


class Goruntu(Temel):
    __tablename__ = "goruntuler"

    id: Mapped[int] = mapped_column(primary_key=True)
    parti_id: Mapped[int] = mapped_column(ForeignKey("partiler.id", ondelete="CASCADE"), index=True)
    dosya_adi: Mapped[str] = mapped_column(String(300))
    dosya_yolu: Mapped[str] = mapped_column(String(500))
    onizleme_yolu: Mapped[str | None] = mapped_column(String(500), nullable=True)
    icerik_turu: Mapped[str] = mapped_column(String(64))
    boyut_bayt: Mapped[int] = mapped_column(Integer)
    is_durumu: Mapped[IsDurum] = mapped_column(
        Enum(IsDurum, name="is_durum"), default=IsDurum.kuyrukta, index=True
    )
    is_hatasi: Mapped[str | None] = mapped_column(Text, nullable=True)
    yuklendi: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=simdi, index=True)
    yukleyen_id: Mapped[int | None] = mapped_column(ForeignKey("kullanicilar.id"), nullable=True)

    sonuc: Mapped[MuayeneSonucu | None] = relationship(back_populates="goruntu", uselist=False)


class MuayeneSonucu(Temel):
    """Sonuc degismezdir; dogrudan degistirme istegi 409 doner."""

    __tablename__ = "muayene_sonuclari"

    id: Mapped[int] = mapped_column(primary_key=True)
    goruntu_id: Mapped[int] = mapped_column(
        ForeignKey("goruntuler.id", ondelete="CASCADE"), unique=True, index=True
    )
    parti_id: Mapped[int] = mapped_column(ForeignKey("partiler.id", ondelete="CASCADE"), index=True)
    karar: Mapped[Karar] = mapped_column(Enum(Karar, name="karar"), index=True)
    ham_karar: Mapped[Karar] = mapped_column(Enum(Karar, name="ham_karar"))
    guven: Mapped[float] = mapped_column(Float)
    karar_esigi: Mapped[float] = mapped_column(Float)
    model_surumu_id: Mapped[int | None] = mapped_column(
        ForeignKey("model_surumleri.id"), index=True, nullable=True
    )
    model_surumu_etiketi: Mapped[str] = mapped_column(String(120))
    onay_bekliyor: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    olusturuldu: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=simdi, index=True)

    goruntu: Mapped[Goruntu] = relationship(back_populates="sonuc")
    duzeltmeler: Mapped[list[Duzeltme]] = relationship(back_populates="sonuc")

    __table_args__ = (
        CheckConstraint("guven >= 0 AND guven <= 1", name="ck_guven_araligi"),
        Index("ix_sonuc_parti_olusturuldu", "parti_id", "olusturuldu"),
    )


class Duzeltme(Temel):
    """Sonuc degistirilmez; duzeltme ayri kayit olarak eklenir."""

    __tablename__ = "duzeltmeler"

    id: Mapped[int] = mapped_column(primary_key=True)
    sonuc_id: Mapped[int] = mapped_column(
        ForeignKey("muayene_sonuclari.id", ondelete="CASCADE"), index=True
    )
    onceki_karar: Mapped[Karar] = mapped_column(Enum(Karar, name="onceki_karar"))
    duzeltilmis_karar: Mapped[Karar] = mapped_column(Enum(Karar, name="duzeltilmis_karar"))
    gerekce: Mapped[str] = mapped_column(Text)
    model_surumu_etiketi: Mapped[str] = mapped_column(String(120))
    duzelten_id: Mapped[int] = mapped_column(ForeignKey("kullanicilar.id"))
    olusturuldu: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=simdi, index=True)

    sonuc: Mapped[MuayeneSonucu] = relationship(back_populates="duzeltmeler")


class HatOlayi(Temel):
    __tablename__ = "hat_olaylari"

    id: Mapped[int] = mapped_column(primary_key=True)
    hat_id: Mapped[int | None] = mapped_column(ForeignKey("hatlar.id", ondelete="CASCADE"), nullable=True)
    parti_id: Mapped[int | None] = mapped_column(ForeignKey("partiler.id", ondelete="CASCADE"), nullable=True)
    tur: Mapped[str] = mapped_column(String(80), index=True)
    ayrinti: Mapped[str | None] = mapped_column(Text, nullable=True)
    olusturuldu: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=simdi, index=True)


class Bildirim(Temel):
    __tablename__ = "bildirimler"

    id: Mapped[int] = mapped_column(primary_key=True)
    tur: Mapped[str] = mapped_column(String(80), index=True)
    baslik: Mapped[str] = mapped_column(String(300))
    govde: Mapped[str | None] = mapped_column(Text, nullable=True)
    parti_id: Mapped[int | None] = mapped_column(ForeignKey("partiler.id", ondelete="SET NULL"), nullable=True)
    hat_id: Mapped[int | None] = mapped_column(ForeignKey("hatlar.id", ondelete="SET NULL"), nullable=True)
    okundu: Mapped[bool] = mapped_column(Boolean, default=False)
    olusturuldu: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=simdi, index=True)


class PartiRaporu(Temel):
    __tablename__ = "parti_raporlari"

    id: Mapped[int] = mapped_column(primary_key=True)
    parti_id: Mapped[int] = mapped_column(ForeignKey("partiler.id", ondelete="CASCADE"), index=True)
    icerik: Mapped[str] = mapped_column(Text)
    olusturuldu: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=simdi, index=True)


class DisaAktarim(Temel):
    __tablename__ = "disa_aktarimlar"

    id: Mapped[int] = mapped_column(primary_key=True)
    tur: Mapped[str] = mapped_column(String(80))
    dosya_yolu: Mapped[str] = mapped_column(String(500))
    satir_sayisi: Mapped[int] = mapped_column(Integer, default=0)
    olusturuldu: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=simdi, index=True)
