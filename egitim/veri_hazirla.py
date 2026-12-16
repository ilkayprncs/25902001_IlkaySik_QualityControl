"""Veri kumesi arsivlerini ortak egitim klasor duzenine cevirir.

Desteklenen kaynaklar (arsivin icerigine bakarak kendiliginden anlasilir):

1. DAGM 2007 endustriyel optik muayene
   https://huggingface.co/datasets/hdtech/dagm_defect_detection_textured_surfaces
   Yapay uretilmis doku yuzey goruntuleri. Bir goruntunun yaninda
   "<numara>_label.PNG" kusur maskesi varsa o goruntu HATALIDIR.

2. Kaggle "casting product image data for quality inspection"
   https://www.kaggle.com/datasets/ravirajsinh45/real-life-industrial-dataset-of-casting-product
   Lisans: CC BY-NC-SA 4.0. Dokum parcasi fotograflari; klasor adlari
   def_front (hatali) ve ok_front (saglam).

Her iki kaynak da gercek kisi verisi icermez (Yonerge 7).

Olusan duzen (egit.py bunu bekler):
  <cikti>/train/{hatali,saglam}/*.png
  <cikti>/test/{hatali,saglam}/*.png

Siniflar her bolumde esitlenir: kalabalik sinif, az olanin sayisina
indirilir. --ekle ile ayni cikti klasorune ikinci bir veri kumesi eklenir;
boylece iki veri kumesiyle birlikte egitilmis tek bir model cikarilabilir.

Kullanim:
  python veri_hazirla.py --arsiv dagm.zip    --cikti veri/karma --boyut 384
  python veri_hazirla.py --arsiv archive.zip --cikti veri/karma --boyut 384 \
      --ekle --en-fazla 1600
"""
from __future__ import annotations

import argparse
import io
import random
import re
import shutil
import zipfile
from pathlib import Path

from PIL import Image

DAGM_BOLUM = {"Train": "train", "Test": "test"}
CASTING_SINIF = {"def_front": "hatali", "ok_front": "saglam"}


def _dagm_mi(adlar: list[str]) -> bool:
    return any("_label." in a.lower() for a in adlar)


def _casting_mi(adlar: list[str]) -> bool:
    return any("/def_front/" in a or "/ok_front/" in a for a in adlar)


def dagm_tara(adlar: list[str]) -> dict[tuple[str, str], tuple[str, str]]:
    """Doner: (bolum, benzersiz_ad) -> (arsiv_yolu, etiket)"""
    kok = adlar[0].split("/", 1)[0] + "/"
    goruntuler: dict[tuple[str, str, str], str] = {}
    maskeliler: set[tuple[str, str, str]] = set()
    for ad in adlar:
        if ad.lower().endswith(".txt"):
            continue
        parca = ad[len(kok):].split("/")
        if len(parca) == 3 and parca[2].upper().endswith(".PNG"):
            goruntuler[(parca[0], parca[1], parca[2][:-4])] = ad
        elif len(parca) == 4 and parca[2] == "Label":
            eslesme = re.match(r"(\d+)_label", parca[3], re.IGNORECASE)
            if eslesme:
                maskeliler.add((parca[0], parca[1], eslesme.group(1)))

    sonuc = {}
    for (sinif, ham_bolum, numara), yol in goruntuler.items():
        bolum = DAGM_BOLUM.get(ham_bolum)
        if bolum is None:
            continue
        etiket = "hatali" if (sinif, ham_bolum, numara) in maskeliler else "saglam"
        sonuc[(bolum, f"dagm_{sinif}_{numara}")] = (yol, etiket)
    return sonuc


def casting_tara(adlar: list[str]) -> dict[tuple[str, str], tuple[str, str]]:
    sonuc = {}
    for ad in adlar:
        parca = ad.split("/")
        if len(parca) < 4:
            continue
        sinif_klasoru = parca[-2]
        etiket = CASTING_SINIF.get(sinif_klasoru)
        if etiket is None:
            continue
        bolum = "train" if "/train/" in ad else "test" if "/test/" in ad else None
        if bolum is None:
            continue
        sonuc[(bolum, f"casting_{Path(parca[-1]).stem}")] = (ad, etiket)
    return sonuc


def main() -> None:
    ayristirici = argparse.ArgumentParser()
    ayristirici.add_argument("--arsiv", required=True, help="veri kumesi zip dosyasi")
    ayristirici.add_argument("--cikti", required=True, help="hedef klasor")
    ayristirici.add_argument("--boyut", type=int, default=384,
                             help="goruntuler bu kenar uzunluguna getirilir")
    ayristirici.add_argument("--tohum", type=int, default=42)
    ayristirici.add_argument("--ekle", action="store_true",
                             help="cikti klasorunu silme, uzerine ekle")
    ayristirici.add_argument("--en-fazla", type=int, default=0,
                             help="bolum basina sinif basina en fazla goruntu (0: sinirsiz)")
    secenek = ayristirici.parse_args()

    rastgele = random.Random(secenek.tohum)
    cikti = Path(secenek.cikti)
    if cikti.exists() and not secenek.ekle:
        shutil.rmtree(cikti)

    with zipfile.ZipFile(secenek.arsiv) as z:
        adlar = [a for a in z.namelist() if not a.endswith("/")]
        if _dagm_mi(adlar):
            kaynak, kayitlar = "DAGM", dagm_tara(adlar)
        elif _casting_mi(adlar):
            kaynak, kayitlar = "casting", casting_tara(adlar)
        else:
            raise SystemExit("arsiv taninmadi: DAGM ya da casting duzeni bekleniyor")
        print(f"kaynak: {kaynak}, {len(kayitlar)} goruntu")

        for bolum in ("train", "test"):
            gruplar: dict[str, list[tuple[str, str]]] = {"hatali": [], "saglam": []}
            for (b, ad), (yol, etiket) in kayitlar.items():
                if b == bolum:
                    gruplar[etiket].append((ad, yol))
            for liste in gruplar.values():
                liste.sort()
                rastgele.shuffle(liste)

            sinir = min(len(gruplar["hatali"]), len(gruplar["saglam"]))
            if secenek.en_fazla:
                sinir = min(sinir, secenek.en_fazla)

            for etiket, liste in gruplar.items():
                klasor = cikti / bolum / etiket
                klasor.mkdir(parents=True, exist_ok=True)
                for ad, yol in liste[:sinir]:
                    with z.open(yol) as f:
                        g = Image.open(io.BytesIO(f.read())).convert("RGB")
                    g = g.resize((secenek.boyut, secenek.boyut), Image.BILINEAR)
                    g.save(klasor / f"{ad}.png", "PNG")
                print(f"  {bolum}/{etiket}: {sinir} goruntu")

    for bolum in ("train", "test"):
        for etiket in ("hatali", "saglam"):
            klasor = cikti / bolum / etiket
            if klasor.is_dir():
                print(f"toplam {bolum}/{etiket}: {len(list(klasor.glob('*.png')))}")
    print(f"hazir: {cikti.resolve()}")


if __name__ == "__main__":
    main()
