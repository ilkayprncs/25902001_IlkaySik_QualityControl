"""Uretim hatti gorsel kalite siniflandirma modelini egitir ve ONNX'e aktarir.

Kullanilan veri seti: DAGM 2007 endustriyel optik muayene veri kumesi
  https://huggingface.co/datasets/hdtech/dagm_defect_detection_textured_surfaces
Goruntuler yapay olarak uretilmis doku yuzeyleridir; gercek kisi verisi icermez.
Arsivi `veri_hazirla.py` ile asagidaki duzene donusturun.

Beklenen dizin yapisi:
  <veri>/train/{hatali,saglam}/*.png
  <veri>/test/{hatali,saglam}/*.png

Kaggle "casting product" veri kumesinin kendi klasor adlari (def_front /
ok_front) da kabul edilir; her iki durumda da alfabetik siralama kusurlu
sinifi 0. indise koyar.

Kullanim:
  pip install -r requirements.txt
  python veri_hazirla.py --arsiv dagm.zip --cikti veri/dagm
  python egit.py --veri veri/dagm --cikti ../kalite.onnx --donem 5
"""
from __future__ import annotations

import argparse
import os
import time

import torch
import torch.nn as nn
from torch.utils.data import DataLoader
from torchvision import datasets, models, transforms

# Sinif sirasi vision servisindeki VISION_SINIF_SIRASI ile AYNI olmalidir.
# ImageFolder alfabetik siralar: hatali=0, saglam=1 (def_front=0, ok_front=1).
SINIF_SIRASI = ["hatali", "saglam"]
KUSURLU_ADLARI = ("hatali", "def")


def veri_yukleyiciler(kok: str, boyut: int, yigin: int):
    egitim_donusumu = transforms.Compose([
        transforms.Resize((boyut, boyut)),
        transforms.RandomHorizontalFlip(),
        transforms.RandomRotation(10),
        transforms.ToTensor(),
        transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
    ])
    test_donusumu = transforms.Compose([
        transforms.Resize((boyut, boyut)),
        transforms.ToTensor(),
        transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
    ])
    egitim = datasets.ImageFolder(os.path.join(kok, "train"), egitim_donusumu)
    test = datasets.ImageFolder(os.path.join(kok, "test"), test_donusumu)
    print(f"siniflar: {egitim.classes} -> {SINIF_SIRASI}")
    assert egitim.classes[0].startswith(KUSURLU_ADLARI), (
        f"0. sinif kusurlu sinif olmali; bulunan: {egitim.classes[0]}"
    )
    return (
        DataLoader(egitim, batch_size=yigin, shuffle=True, num_workers=2),
        DataLoader(test, batch_size=yigin, shuffle=False, num_workers=2),
    )


def model_kur() -> nn.Module:
    """ImageNet'te onceden egitilmis ResNet18'i iki sinifa uyarlar."""
    model = models.resnet18(weights=models.ResNet18_Weights.IMAGENET1K_V1)
    model.fc = nn.Linear(model.fc.in_features, 2)
    return model


def dogrulugu_olc(model: nn.Module, yukleyici: DataLoader, aygit: str) -> float:
    model.eval()
    dogru = toplam = 0
    with torch.no_grad():
        for girdi, etiket in yukleyici:
            girdi, etiket = girdi.to(aygit), etiket.to(aygit)
            tahmin = model(girdi).argmax(1)
            dogru += (tahmin == etiket).sum().item()
            toplam += etiket.numel()
    return dogru / max(1, toplam)


def main() -> None:
    ayrıstirici = argparse.ArgumentParser()
    ayrıstirici.add_argument("--veri", default="veri/dagm")
    ayrıstirici.add_argument("--cikti", default="kalite.onnx")
    ayrıstirici.add_argument("--donem", type=int, default=5)
    ayrıstirici.add_argument("--yigin", type=int, default=32)
    ayrıstirici.add_argument("--boyut", type=int, default=224)
    ayrıstirici.add_argument("--ogrenme-orani", type=float, default=3e-4)
    ayrıstirici.add_argument("--surdur", default="",
                             help="daha once kaydedilmis .pt dosyasindan devam et")
    secenek = ayrıstirici.parse_args()

    aygit = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"aygit: {aygit}")
    egitim_yukleyici, test_yukleyici = veri_yukleyiciler(
        secenek.veri, secenek.boyut, secenek.yigin
    )

    model = model_kur()
    if secenek.surdur:
        model.load_state_dict(torch.load(secenek.surdur, map_location="cpu"))
        print(f"agirliklar yuklendi: {secenek.surdur}")
    model = model.to(aygit)
    kayip_fn = nn.CrossEntropyLoss()
    eniyileyici = torch.optim.AdamW(model.parameters(), lr=secenek.ogrenme_orani)
    # Ogrenme orani donemler boyunca kosinus egrisiyle dusurulur; son donemlerde
    # kucuk adimlar dogrulugu belirgin sekilde artirir.
    planlayici = torch.optim.lr_scheduler.CosineAnnealingLR(
        eniyileyici, T_max=secenek.donem
    )
    en_iyi_dogruluk = 0.0

    for donem in range(1, secenek.donem + 1):
        model.train()
        baslangic, toplam_kayip = time.time(), 0.0
        for girdi, etiket in egitim_yukleyici:
            girdi, etiket = girdi.to(aygit), etiket.to(aygit)
            eniyileyici.zero_grad()
            kayip = kayip_fn(model(girdi), etiket)
            kayip.backward()
            eniyileyici.step()
            toplam_kayip += kayip.item() * etiket.numel()
        planlayici.step()
        dogruluk = dogrulugu_olc(model, test_yukleyici, aygit)
        print(
            f"donem {donem}/{secenek.donem} kayip={toplam_kayip/len(egitim_yukleyici.dataset):.4f} "
            f"test_dogrulugu={dogruluk:.4f} sure={time.time()-baslangic:.0f}s",
            flush=True,
        )
        # En iyi donemin agirliklari saklanir; son donem daha kotu olursa
        # disa aktarimda en iyi model kullanilir.
        if dogruluk > en_iyi_dogruluk:
            en_iyi_dogruluk = dogruluk
            en_iyi_agirlik = {a: d.detach().cpu().clone() for a, d in model.state_dict().items()}
            # Egitim yarida kesilse de en iyi agirliklar kaybolmasin diye
            # her iyilesmede diske yazilir; --surdur ile devam edilebilir.
            ara_yol = os.path.splitext(secenek.cikti)[0] + ".eniyi.pt"
            torch.save(en_iyi_agirlik, ara_yol)
            print(f"  ara kayit: {ara_yol} (dogruluk={dogruluk:.4f})", flush=True)

    if en_iyi_dogruluk > 0:
        model.load_state_dict(en_iyi_agirlik)

    # Agirliklar .pt olarak da saklanir: egitimi --surdur ile uzatmak
    # gerekirse sifirdan baslamak gerekmesin.
    agirlik_yolu = os.path.splitext(secenek.cikti)[0] + ".pt"
    torch.save(model.state_dict(), agirlik_yolu)
    print(f"agirliklar yazildi: {agirlik_yolu}")
    son_dogruluk = dogrulugu_olc(model, test_yukleyici, aygit)
    print(f"son test dogrulugu: {son_dogruluk:.4f} (en iyi donem secildi)")
    if son_dogruluk < 0.85:
        print("UYARI: dogruluk %85'in altinda; daha fazla donem ya da veri gerekli.")

    # --- ONNX'e aktar (CPU, sabit girdi boyutu) ---
    model.eval().cpu()
    ornek = torch.randn(1, 3, secenek.boyut, secenek.boyut)
    torch.onnx.export(
        model, ornek, secenek.cikti,
        input_names=["girdi"], output_names=["skorlar"],
        dynamic_axes={"girdi": {0: "yigin"}, "skorlar": {0: "yigin"}},
        opset_version=17,
    )
    print(f"ONNX yazildi: {secenek.cikti}")
    print(f"VISION_SINIF_SIRASI={','.join(SINIF_SIRASI)} olarak ayarlayin.")
    print(f"Modeli sunucuya yukleyin: POST /api/model-surumleri (dosya={secenek.cikti})")


if __name__ == "__main__":
    main()
