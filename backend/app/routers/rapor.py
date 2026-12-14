"""Onbellekli rapor ucu (X-Cache: HIT / MISS)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.ayarlar import ayarlar
from app.bagimliliklar import mevcut_kullanici
from app.modeller import Duzeltme, Hat, Karar, Kullanici, MuayeneSonucu, Parti
from app.servisler.onbellek import onbellek_oku, onbellek_yaz
from app.vt import oturum_al

yonlendirici = APIRouter(prefix="/api", tags=["rapor"])


def _oran(pay: int, payda: int) -> float:
    return round(pay / payda, 4) if payda else 0.0


def _rapor_hesapla(oturum: Session, hat_id: int | None, parti_id: int | None) -> dict:
    kosullar = []
    if hat_id is not None:
        kosullar.append(Parti.hat_id == hat_id)
    if parti_id is not None:
        kosullar.append(MuayeneSonucu.parti_id == parti_id)

    saglam_say = func.sum(case((MuayeneSonucu.karar == Karar.saglam, 1), else_=0))
    hatali_say = func.sum(case((MuayeneSonucu.karar == Karar.hatali, 1), else_=0))
    belirsiz_say = func.sum(case((MuayeneSonucu.karar == Karar.belirsiz, 1), else_=0))

    # --- Parti bazinda ---
    parti_satirlari = oturum.execute(
        select(
            Parti.id, Parti.kod, Parti.hat_id, Parti.durum,
            func.count(MuayeneSonucu.id), saglam_say, hatali_say, belirsiz_say,
        )
        .join(MuayeneSonucu, MuayeneSonucu.parti_id == Parti.id, isouter=True)
        .where(*kosullar)
        .group_by(Parti.id, Parti.kod, Parti.hat_id, Parti.durum)
        .order_by(Parti.id)
    ).all()

    partiler = []
    for pid, kod, p_hat_id, durum, toplam, saglam, hatali, belirsiz in parti_satirlari:
        saglam, hatali, belirsiz = int(saglam or 0), int(hatali or 0), int(belirsiz or 0)
        kararli = saglam + hatali
        partiler.append({
            "parti_id": pid, "parti_kodu": kod, "hat_id": p_hat_id,
            "durum": durum.value if hasattr(durum, "value") else str(durum),
            "toplam_muayene": int(toplam or 0),
            "saglam": saglam, "hatali": hatali, "belirsiz": belirsiz,
            "hata_orani": _oran(hatali, kararli),
            "belirsiz_orani": _oran(belirsiz, int(toplam or 0)),
        })

    # --- Hat bazinda ---
    hat_satirlari = oturum.execute(
        select(
            Hat.id, Hat.ad, func.count(MuayeneSonucu.id), saglam_say, hatali_say, belirsiz_say,
        )
        .join(Parti, Parti.hat_id == Hat.id, isouter=True)
        .join(MuayeneSonucu, MuayeneSonucu.parti_id == Parti.id, isouter=True)
        .where(*kosullar)
        .group_by(Hat.id, Hat.ad)
        .order_by(Hat.id)
    ).all()

    hatlar = []
    for h_id, ad, toplam, saglam, hatali, belirsiz in hat_satirlari:
        saglam, hatali, belirsiz = int(saglam or 0), int(hatali or 0), int(belirsiz or 0)
        kararli = saglam + hatali
        hatlar.append({
            "hat_id": h_id, "hat_adi": ad, "toplam_muayene": int(toplam or 0),
            "saglam": saglam, "hatali": hatali, "belirsiz": belirsiz,
            "hata_orani": _oran(hatali, kararli),
            "belirsiz_orani": _oran(belirsiz, int(toplam or 0)),
        })

    # --- Model surumune gore muhendis duzeltme orani ---
    surum_satirlari = oturum.execute(
        select(MuayeneSonucu.model_surumu_etiketi, func.count(MuayeneSonucu.id))
        .join(Parti, Parti.id == MuayeneSonucu.parti_id)
        .where(*kosullar)
        .group_by(MuayeneSonucu.model_surumu_etiketi)
    ).all()
    duzeltme_satirlari = oturum.execute(
        select(Duzeltme.model_surumu_etiketi, func.count(func.distinct(Duzeltme.sonuc_id)))
        .join(MuayeneSonucu, MuayeneSonucu.id == Duzeltme.sonuc_id)
        .join(Parti, Parti.id == MuayeneSonucu.parti_id)
        .where(*kosullar)
        .group_by(Duzeltme.model_surumu_etiketi)
    ).all()
    duzeltme_sayilari = {etiket: int(sayi) for etiket, sayi in duzeltme_satirlari}

    model_surumleri = [
        {
            "model_surumu": etiket,
            "toplam_sonuc": int(sayi),
            "duzeltilen_sonuc": duzeltme_sayilari.get(etiket, 0),
            "duzeltme_orani": _oran(duzeltme_sayilari.get(etiket, 0), int(sayi)),
        }
        for etiket, sayi in surum_satirlari
    ]

    genel_toplam = sum(p["toplam_muayene"] for p in partiler)
    genel_hatali = sum(p["hatali"] for p in partiler)
    genel_saglam = sum(p["saglam"] for p in partiler)
    genel_belirsiz = sum(p["belirsiz"] for p in partiler)

    return {
        "suzgec": {"hat_id": hat_id, "parti_id": parti_id},
        "genel": {
            "toplam_muayene": genel_toplam,
            "hata_orani": _oran(genel_hatali, genel_saglam + genel_hatali),
            "belirsiz_orani": _oran(genel_belirsiz, genel_toplam),
        },
        "hatlar": hatlar,
        "partiler": partiler,
        "model_surumleri": model_surumleri,
        "esikler": {
            "karar_esigi": ayarlar().KARAR_ESIGI,
            "pencere": ayarlar().PENCERE,
            "hata_orani_esigi": ayarlar().HATA_ORANI_ESIGI,
        },
    }


@yonlendirici.get("/rapor")
def rapor(
    yanit: Response,
    hat_id: int | None = Query(default=None),
    parti_id: int | None = Query(default=None),
    oturum: Session = Depends(oturum_al),
    _: Kullanici = Depends(mevcut_kullanici),
) -> dict:
    """Rapor Redis'te ONBELLEK_SN saniye tutulur; X-Cache basligi HIT ya da MISS."""
    anahtar = f"rapor:{hat_id}:{parti_id}"
    onbellekten = onbellek_oku(anahtar)
    if onbellekten is not None:
        yanit.headers["X-Cache"] = "HIT"
        return onbellekten

    veri = _rapor_hesapla(oturum, hat_id, parti_id)
    onbellek_yaz(anahtar, veri)
    yanit.headers["X-Cache"] = "MISS"
    return veri
