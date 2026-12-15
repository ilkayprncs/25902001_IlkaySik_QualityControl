"""DAGM doku yuzey veri kumesini egitim klasor duzenine donusturur.

Veri kumesi: DAGM 2007 "weakly supervised learning for industrial optical
inspection" — yapay olarak uretilmis doku yuzey goruntuleri ve kusur maskeleri.
Acik kopya: https://huggingface.co/datasets/hdtech/dagm_defect_detection_textured_surfaces

Bir goruntunun yaninda "<numara>_label.PNG" maskesi varsa o goruntu KUSURLUDUR.
Maskesi olmayan goruntu kusursuzdur. Veri kumesi dengesiz oldugu icin
(yaklasik 1 kusurlu / 7 kusursuz) her bolumde kusursuz goruntuler kusurlu
sayisina esitlenerek secilir.

Olusan duzen (egit.py bunu bekler):
  <cikti>/train/hatali/*.png
  <cikti>/train/saglam/*.png
  <cikti>/test/hatali/*.png
  <cikti>/test/saglam/*.png

Kullanim:
  python veri_hazirla.py --arsiv dagm.zip --cikti veri/dagm --boyut 256
"""
from __future__ import annotations

import argparse
import io
import random
import re
import zipfile
from pathlib import Path

from PIL import Image

KOK = "dagm_defect_detection_textured_surfaces/"
BOLUM = {"Train": "train", "Test": "test"}


def arsivi_tara(z: zipfile.ZipFile) -> tuple[dict, set]:
    """Arsivdeki goruntuleri ve kusur maskesi olan goruntuleri bulur."""
    goruntuler: dict[tuple[str, str, str], str] = {}
    maskeliler: set[tuple[str, str, str]] = set()
    for ad in z.namelist():
        if ad.endswith("/") or ad.lower().endswith(".txt"):
            continue
        parca = ad[len(KOK):].split("/")
        if len(parca) == 3 and parca[2].upper().endswith(".PNG"):
            goruntuler[(parca[0], parca[1], parca[2][:-4])] = ad
        elif len(parca) == 4 and parca[2] == "Label":
            eslesme = re.match(r"(\d+)_label", parca[3], re.IGNORECASE)
            if eslesme:
                maskeliler.add((parca[0], parca[1], eslesme.group(1)))
    return goruntuler, maskeliler


def main() -> None:
    ayristirici = argparse.ArgumentParser()
    ayristirici.add_argument("--arsiv", required=True, help="DAGM zip dosyasi")
    ayristirici.add_argument("--cikti", required=True, help="hedef klasor")
    ayristirici.add_argument("--boyut", type=int, default=256,
                             help="goruntuler bu kenar uzunluguna kucultulur")
    ayristirici.add_argument("--tohum", type=int, default=42)
    secenek = ayristirici.parse_args()

    rastgele = random.Random(secenek.tohum)
    cikti = Path(secenek.cikti)
    with zipfile.ZipFile(secenek.arsiv) as z:
        goruntuler, maskeliler = arsivi_tara(z)
        print(f"arsivde {len(goruntuler)} goruntu, {len(maskeliler)} kusurlu")

        for ham_bolum, hedef_bolum in BOLUM.items():
            hatali = [k for k in goruntuler if k[1] == ham_bolum and k in maskeliler]
            saglam = [k for k in goruntuler if k[1] == ham_bolum and k not in maskeliler]
            rastgele.shuffle(saglam)
            saglam = saglam[: len(hatali)]  # sinif dengesi
            for etiket, anahtarlar in (("hatali", hatali), ("saglam", saglam)):
                klasor = cikti / hedef_bolum / etiket
                klasor.mkdir(parents=True, exist_ok=True)
                for sinif, _, numara in sorted(anahtarlar):
                    kaynak = goruntuler[(sinif, ham_bolum, numara)]
                    with z.open(kaynak) as f:
                        g = Image.open(io.BytesIO(f.read())).convert("RGB")
                    g = g.resize((secenek.boyut, secenek.boyut), Image.BILINEAR)
                    g.save(klasor / f"{sinif}_{numara}.png", "PNG")
                print(f"{hedef_bolum}/{etiket}: {len(anahtarlar)} goruntu")
    print(f"hazir: {cikti.resolve()}")


if __name__ == "__main__":
    main()
