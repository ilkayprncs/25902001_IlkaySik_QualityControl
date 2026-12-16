"""VISION_MODU=gercek yolunu sinamak icin kucuk bir ONNX modeli uretir.

Bu model EGITILMIS model DEGILDIR; yalnizca ONNX Runtime boru hattinin
(goruntu okuma -> on isleme -> cikarim -> karar) calistigini dogrular.
Parcanin ortalama parlakligina bakar: koyu -> hatali, acik -> saglam.

Puanlanan model egit.py ile Kaggle dokum veri setinden uretilir.

Kullanim:  pip install onnx && python duman_modeli_uret.py --cikti duman.onnx
"""
from __future__ import annotations

import argparse

import numpy as np
import onnx
from onnx import TensorProto, helper, numpy_helper


def uret(cikti: str, boyut: int = 224) -> None:
    # Girdi: NCHW, normalize edilmis (vision servisi boyle gonderir)
    # Yukseklik/genislik dinamik birakilir: model GlobalAveragePool kullandigi
    # icin her girdi boyutunda calisir, VISION_GIRDI_BOYUTU ne olursa olsun.
    girdi = helper.make_tensor_value_info(
        "girdi", TensorProto.FLOAT, [1, 3, "yukseklik", "genislik"]
    )
    skorlar = helper.make_tensor_value_info("skorlar", TensorProto.FLOAT, [1, 2])

    # GlobalAveragePool -> [1,3,1,1] -> Flatten -> [1,3] -> Gemm -> [1,2] -> Softmax
    agirlik = numpy_helper.from_array(
        np.array([[-2.0, -2.0, -2.0], [2.0, 2.0, 2.0]], dtype=np.float32), name="A"
    )
    sapma = numpy_helper.from_array(np.array([0.0, 0.0], dtype=np.float32), name="b")

    dugumler = [
        helper.make_node("GlobalAveragePool", ["girdi"], ["havuz"]),
        helper.make_node("Flatten", ["havuz"], ["duz"], axis=1),
        helper.make_node("Gemm", ["duz", "A", "b"], ["ham"], transB=1),
        helper.make_node("Softmax", ["ham"], ["skorlar"], axis=1),
    ]

    graf = helper.make_graph(
        dugumler, "duman-modeli", [girdi], [skorlar], initializer=[agirlik, sapma]
    )
    model = helper.make_model(
        graf, opset_imports=[helper.make_opsetid("", 17)], producer_name="kkontrol-duman"
    )
    model.ir_version = 9
    onnx.checker.check_model(model)
    onnx.save(model, cikti)
    print(f"yazildi: {cikti}  (siniflar: hatali, saglam)")


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--cikti", default="duman.onnx")
    a.add_argument("--boyut", type=int, default=224)
    uret(**vars(a.parse_args()))
