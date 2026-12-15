#!/bin/sh
# Imaj olusturulurken MODEL_URL ile indirilen model, calisma aninda
# VISION_MODEL_YOLU'nun gosterdigi yere (varsayilan: modeller volume'u)
# kopyalanir. Orada zaten bir model varsa DOKUNULMAZ: API ile yuklenen
# surum her zaman onceliklidir.
set -eu

HEDEF="${VISION_MODEL_YOLU:-/veri/modeller/kalite.onnx}"
KAYNAK="${MODEL_IMAJ_YOLU:-/modeller/kalite.onnx}"

if [ ! -f "$HEDEF" ] && [ -f "$KAYNAK" ]; then
  mkdir -p "$(dirname "$HEDEF")"
  cp "$KAYNAK" "$HEDEF.gecici"
  mv "$HEDEF.gecici" "$HEDEF"
  echo "[model] imajdaki model kullanima alindi: $HEDEF"
fi

exec "$@"
