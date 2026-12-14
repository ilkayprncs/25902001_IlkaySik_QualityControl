"""Is kurallari: kayan pencere hesabi ve parti durdurma."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ayarlar import ayarlar
from app.modeller import (
    Bildirim, HatOlayi, Karar, ModelSurumu, MuayeneSonucu, Parti, PartiDurum,
)


def aktif_model(oturum: Session) -> ModelSurumu | None:
    return oturum.scalar(select(ModelSurumu).where(ModelSurumu.aktif.is_(True)))


def karar_uygula(ham_karar: str, guven: float) -> tuple[Karar, Karar, bool]:
    """Guven skoru esigin altindaysa karar 'belirsiz' olur ve onaya duser.

    Doner: (nihai_karar, ham_karar, onay_bekliyor)
    """
    esik = ayarlar().KARAR_ESIGI
    ham = Karar(ham_karar)
    if guven < esik:
        return Karar.belirsiz, ham, True
    return ham, ham, False


def kayan_pencere_orani(oturum: Session, parti_id: int) -> tuple[int, int, float]:
    """Son PENCERE kararin hatali oranini hesaplar.

    Orana yalnizca 'saglam' ve 'hatali' kararlar girer; 'belirsiz' sayilmaz.
    Doner: (pencere_boyutu, hatali_sayisi, oran)
    """
    pencere = ayarlar().PENCERE
    kararlar = oturum.scalars(
        select(MuayeneSonucu.karar)
        .where(
            MuayeneSonucu.parti_id == parti_id,
            MuayeneSonucu.karar.in_([Karar.saglam, Karar.hatali]),
        )
        .order_by(MuayeneSonucu.olusturuldu.desc(), MuayeneSonucu.id.desc())
        .limit(pencere)
    ).all()
    toplam = len(kararlar)
    if toplam == 0:
        return 0, 0, 0.0
    hatali = sum(1 for k in kararlar if k == Karar.hatali)
    return toplam, hatali, hatali / toplam


def parti_durdurma_denetimi(oturum: Session, parti_id: int) -> bool:
    """Esik asildiysa partiyi durdurur ve bildirim uretir.

    Parti satiri kilitlenerek okunur; es zamanli iki goruntu ayni anda
    islense bile parti bir kez durdurulur ve tek bildirim uretilir.
    """
    a = ayarlar()
    parti = oturum.scalar(select(Parti).where(Parti.id == parti_id).with_for_update())
    if parti is None or parti.durum is not PartiDurum.acik:
        return False

    toplam, hatali, oran = kayan_pencere_orani(oturum, parti_id)
    if toplam == 0 or oran <= a.HATA_ORANI_ESIGI:
        return False

    parti.durum = PartiDurum.durduruldu
    parti.durdurma_nedeni = (
        f"Son {toplam} kararin {hatali} tanesi hatali (oran {oran:.2f} > "
        f"esik {a.HATA_ORANI_ESIGI:.2f})."
    )
    oturum.add(parti)
    oturum.add(
        HatOlayi(
            hat_id=parti.hat_id,
            parti_id=parti.id,
            tur="parti_durduruldu",
            ayrinti=parti.durdurma_nedeni,
        )
    )
    oturum.add(
        Bildirim(
            tur="parti_durduruldu",
            baslik=f"Parti durduruldu: {parti.kod}",
            govde=parti.durdurma_nedeni,
            parti_id=parti.id,
            hat_id=parti.hat_id,
        )
    )
    oturum.commit()
    return True
