"""Dokum parcasi kalite siniflandirma modelini egitir ve ONNX'e aktarir.

Veri seti: Kaggle "casting product image data for quality inspection"
  https://www.kaggle.com/datasets/ravirajsinh45/real-life-industrial-dataset-of-casting-product
Lisans: CC BY-NC-SA 4.0 (ticari olmayan kullanim) -> README'de belirtilmistir.

Beklenen dizin yapisi (Kaggle arsivindeki gibi):
  veri/casting_data/train/{def_front,ok_front}/*.jpeg
  veri/casting_data/test/{def_front,ok_front}/*.jpeg

Kullanim:
  pip install -r requirements.txt
  python egit.py --veri veri/casting_data --cikti ../kalite.onnx --donem 5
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
# ImageFolder alfabetik siralar: def_front=0 (hatali), ok_front=1 (saglam)
SINIF_SIRASI = ["hatali", "saglam"]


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
    assert egitim.classes[0].startswith("def"), "0. sinif 'def_front' (hatali) olmali"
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
    ayrıstirici.add_argument("--veri", default="veri/casting_data")
    ayrıstirici.add_argument("--cikti", default="kalite.onnx")
    ayrıstirici.add_argument("--donem", type=int, default=5)
    ayrıstirici.add_argument("--yigin", type=int, default=32)
    ayrıstirici.add_argument("--boyut", type=int, default=224)
    ayrıstirici.add_argument("--ogrenme-orani", type=float, default=3e-4)
    secenek = ayrıstirici.parse_args()

    aygit = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"aygit: {aygit}")
    egitim_yukleyici, test_yukleyici = veri_yukleyiciler(
        secenek.veri, secenek.boyut, secenek.yigin
    )

    model = model_kur().to(aygit)
    kayip_fn = nn.CrossEntropyLoss()
    eniyileyici = torch.optim.AdamW(model.parameters(), lr=secenek.ogrenme_orani)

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
        dogruluk = dogrulugu_olc(model, test_yukleyici, aygit)
        print(
            f"donem {donem}/{secenek.donem} kayip={toplam_kayip/len(egitim_yukleyici.dataset):.4f} "
            f"test_dogrulugu={dogruluk:.4f} sure={time.time()-baslangic:.0f}s"
        )

    son_dogruluk = dogrulugu_olc(model, test_yukleyici, aygit)
    print(f"son test dogrulugu: {son_dogruluk:.4f}")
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
