"""Arka plan isleri (worker servisinde, Redis kuyrugu uzerinden calisir)."""
from __future__ import annotations

import csv
import json
import os
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ayarlar import ayarlar
from app.modeller import (
    Bildirim, DisaAktarim, Duzeltme, Goruntu, HatOlayi, IsDurum, Karar,
    ModelSurumu, MuayeneSonucu, Parti, PartiRaporu,
)
from app.servisler import vision_istemcisi
from app.servisler.kurallar import karar_uygula, parti_durdurma_denetimi
from app.vt import OturumFabrikasi


def _onizleme_uret(kaynak: str, hedef: str) -> str | None:
    """Kucuk onizleme uretir (256px)."""
    try:
        from PIL import Image

        os.makedirs(os.path.dirname(hedef), exist_ok=True)
        with Image.open(kaynak) as resim:
            resim = resim.convert("RGB")
            resim.thumbnail((256, 256))
            resim.save(hedef, "JPEG", quality=80)
        return hedef
    except Exception:
        return None


# --- Is 1: goruntuyu siniflandir ------------------------------------------
def goruntu_siniflandir(goruntu_id: int) -> dict:
    """Goruntuyu aktif model surumuyle siniflandirir ve onizleme uretir."""
    oturum: Session = OturumFabrikasi()
    try:
        goruntu = oturum.get(Goruntu, goruntu_id)
        if goruntu is None:
            return {"durum": "goruntu_yok", "goruntu_id": goruntu_id}
        if goruntu.sonuc is not None:
            return {"durum": "zaten_var", "goruntu_id": goruntu_id}

        model = oturum.scalar(select(ModelSurumu).where(ModelSurumu.aktif.is_(True)))
        model_yolu = model.dosya_yolu if model else None
        model_etiketi = model.etiket if model else "model-yok"

        try:
            cevap = vision_istemcisi.siniflandir(
                dosya_yolu=goruntu.dosya_yolu,
                dosya_adi=goruntu.dosya_adi,
                model_yolu=model_yolu,
            )
        except Exception as hata_:
            goruntu.is_durumu = IsDurum.hata
            goruntu.is_hatasi = str(hata_)[:500]
            oturum.commit()
            raise

        guven = float(cevap["guven"])
        nihai, ham, onay = karar_uygula(cevap["karar"], guven)

        sonuc = MuayeneSonucu(
            goruntu_id=goruntu.id,
            parti_id=goruntu.parti_id,
            karar=nihai,
            ham_karar=ham,
            guven=guven,
            karar_esigi=ayarlar().KARAR_ESIGI,
            model_surumu_id=model.id if model else None,
            model_surumu_etiketi=model_etiketi,
            onay_bekliyor=onay,
        )
        oturum.add(sonuc)

        onizleme = _onizleme_uret(
            goruntu.dosya_yolu,
            os.path.join(ayarlar().VERI_DIZINI, "onizleme", f"{goruntu.id}.jpg"),
        )
        goruntu.onizleme_yolu = onizleme
        goruntu.is_durumu = IsDurum.tamamlandi
        goruntu.is_hatasi = None

        if onay:
            oturum.add(
                Bildirim(
                    tur="belirsiz_sonuc",
                    baslik=f"Belirsiz sonuc onaya dustu: {goruntu.dosya_adi}",
                    govde=f"Guven {guven:.2f} < esik {ayarlar().KARAR_ESIGI:.2f}",
                    parti_id=goruntu.parti_id,
                )
            )
        oturum.commit()

        durduruldu = parti_durdurma_denetimi(oturum, goruntu.parti_id)
        return {
            "durum": "tamam",
            "goruntu_id": goruntu.id,
            "karar": nihai.value,
            "guven": guven,
            "model_surumu": model_etiketi,
            "parti_durduruldu": durduruldu,
        }
    finally:
        oturum.close()


# --- Is 2: vardiya sonu parti raporu ---------------------------------------
def parti_raporu_uret(parti_id: int) -> dict:
    """Vardiya sonunda parti raporu uretir."""
    oturum: Session = OturumFabrikasi()
    try:
        parti = oturum.get(Parti, parti_id)
        if parti is None:
            return {"durum": "parti_yok", "parti_id": parti_id}

        sonuclar = oturum.scalars(
            select(MuayeneSonucu).where(MuayeneSonucu.parti_id == parti_id)
        ).all()
        toplam = len(sonuclar)
        hatali = sum(1 for s in sonuclar if s.karar is Karar.hatali)
        saglam = sum(1 for s in sonuclar if s.karar is Karar.saglam)
        belirsiz = sum(1 for s in sonuclar if s.karar is Karar.belirsiz)
        kararli = saglam + hatali

        icerik = {
            "parti_id": parti.id,
            "parti_kodu": parti.kod,
            "hat_id": parti.hat_id,
            "durum": parti.durum.value,
            "toplam_muayene": toplam,
            "saglam": saglam,
            "hatali": hatali,
            "belirsiz": belirsiz,
            "hata_orani": round(hatali / kararli, 4) if kararli else 0.0,
            "belirsiz_orani": round(belirsiz / toplam, 4) if toplam else 0.0,
            "uretildi": datetime.now(timezone.utc).isoformat(),
        }
        rapor = PartiRaporu(parti_id=parti.id, icerik=json.dumps(icerik, ensure_ascii=False))
        oturum.add(rapor)
        oturum.add(
            Bildirim(
                tur="parti_raporu",
                baslik=f"Vardiya sonu parti raporu hazir: {parti.kod}",
                govde=json.dumps(icerik, ensure_ascii=False),
                parti_id=parti.id,
                hat_id=parti.hat_id,
            )
        )
        oturum.add(HatOlayi(hat_id=parti.hat_id, parti_id=parti.id, tur="parti_raporu"))
        oturum.commit()
        return {"durum": "tamam", "rapor_id": rapor.id, "icerik": icerik}
    finally:
        oturum.close()


# --- Is 3: duzeltmeleri CSV olarak disa aktar ------------------------------
def duzeltmeleri_disa_aktar() -> dict:
    """Mühendis duzeltmelerini yeniden egitim icin CSV'ye yazar."""
    oturum: Session = OturumFabrikasi()
    try:
        satirlar = oturum.execute(
            select(
                Goruntu.dosya_adi,
                MuayeneSonucu.karar,
                Duzeltme.duzeltilmis_karar,
                Duzeltme.gerekce,
                Duzeltme.model_surumu_etiketi,
                MuayeneSonucu.guven,
                Duzeltme.olusturuldu,
            )
            .join(MuayeneSonucu, MuayeneSonucu.id == Duzeltme.sonuc_id)
            .join(Goruntu, Goruntu.id == MuayeneSonucu.goruntu_id)
            .order_by(Duzeltme.olusturuldu)
        ).all()

        dizin = os.path.join(ayarlar().VERI_DIZINI, "disa_aktarim")
        os.makedirs(dizin, exist_ok=True)
        damga = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        yol = os.path.join(dizin, f"duzeltmeler-{damga}.csv")
        with open(yol, "w", newline="", encoding="utf-8") as dosya:
            yazici = csv.writer(dosya)
            yazici.writerow(
                ["goruntu_adi", "model_karari", "duzeltilmis_karar", "gerekce",
                 "model_surumu", "guven", "tarih"]
            )
            for satir in satirlar:
                yazici.writerow([
                    satir[0], satir[1].value, satir[2].value, satir[3],
                    satir[4], f"{satir[5]:.4f}", satir[6].isoformat(),
                ])

        kayit = DisaAktarim(tur="duzeltme_csv", dosya_yolu=yol, satir_sayisi=len(satirlar))
        oturum.add(kayit)
        oturum.add(
            Bildirim(
                tur="duzeltme_disa_aktarim",
                baslik="Duzeltmeler CSV olarak disa aktarildi",
                govde=f"{len(satirlar)} satir -> {yol}",
            )
        )
        oturum.commit()
        return {"durum": "tamam", "dosya_yolu": yol, "satir_sayisi": len(satirlar)}
    finally:
        oturum.close()


# --- Is 4: kisisel veri saklama suresi -------------------------------------
def eski_goruntuleri_sil() -> dict:
    """Saklama suresi dolan goruntu dosyalarini siler (KVKK)."""
    oturum: Session = OturumFabrikasi()
    try:
        sinir = datetime.now(timezone.utc) - timedelta(days=ayarlar().GORUNTU_SAKLAMA_GUN)
        goruntuler = oturum.scalars(select(Goruntu).where(Goruntu.yuklendi < sinir)).all()
        silinen = 0
        for goruntu in goruntuler:
            for yol in (goruntu.dosya_yolu, goruntu.onizleme_yolu):
                if yol and os.path.exists(yol):
                    try:
                        os.remove(yol)
                        silinen += 1
                    except OSError:
                        pass
        oturum.commit()
        return {"durum": "tamam", "silinen_dosya": silinen}
    finally:
        oturum.close()
