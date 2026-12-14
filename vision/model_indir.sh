#!/usr/bin/env bash
# Model dosyasini imaj olusturulurken indirir. Model git deposunda TUTULMAZ.
# Kullanim: MODEL_URL=https://.../kalite.onnx ./model_indir.sh
set -euo pipefail

HEDEF="${MODEL_HEDEF:-/modeller/kalite.onnx}"
mkdir -p "$(dirname "$HEDEF")"

if [ -z "${MODEL_URL:-}" ]; then
  echo "[model] MODEL_URL bos; model /veri/modeller volume'unden okunacak."
  exit 0
fi

echo "[model] indiriliyor: $MODEL_URL"
python - "$MODEL_URL" "$HEDEF" <<'PY'
import sys, urllib.request
kaynak, hedef = sys.argv[1], sys.argv[2]
urllib.request.urlretrieve(kaynak, hedef + ".gecici")
PY
mv "$HEDEF.gecici" "$HEDEF"
echo "[model] hazir: $HEDEF ($(stat -c%s "$HEDEF") bayt)"
