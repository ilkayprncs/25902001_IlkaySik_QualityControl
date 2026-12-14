#!/usr/bin/env bash
# Onceki surume doner: ./scripts/rollback.sh <etiket>
# Etiket, GHCR'deki imaj etiketidir (genellikle commit SHA).
set -euo pipefail
cd "$(dirname "$0")/.."

if [ $# -lt 1 ]; then
  echo "kullanim: $0 <etiket>   (orn. $0 a1b2c3d)" >&2
  exit 1
fi

ETIKET="$1"
[ -f .env ] && set -a && . ./.env && set +a

DEPO="${IMAJ_DEPOSU:-ghcr.io/${GITHUB_DEPOSU:-ornek/kkontrol}}"

echo "[rollback] hedef etiket: $ETIKET"
export WEB_IMAJ="${DEPO}-web:${ETIKET}"
export VISION_IMAJ="${DEPO}-vision:${ETIKET}"
export SURUM="$ETIKET"

# .env dosyasindaki surum bilgisini de guncelle ki yeniden baslatmada korunsun.
if [ -f .env ]; then
  grep -v -E '^(SURUM|WEB_IMAJ|VISION_IMAJ)=' .env > .env.gecici || true
  {
    echo "SURUM=$SURUM"
    echo "WEB_IMAJ=$WEB_IMAJ"
    echo "VISION_IMAJ=$VISION_IMAJ"
  } >> .env.gecici
  mv .env.gecici .env
fi

echo "[rollback] imajlar cekiliyor"
docker compose pull web worker vision || true

echo "[rollback] servisler yeniden olusturuluyor"
docker compose up -d --no-build web worker vision nginx

echo "[rollback] saglik bekleniyor"
for _ in $(seq 1 60); do
  if curl -fsS "http://localhost:${NGINX_PORT:-80}/saglik" >/dev/null 2>&1; then
    echo "[rollback] tamam; /saglik yaniti:"
    curl -fsS "http://localhost:${NGINX_PORT:-80}/saglik"
    echo
    exit 0
  fi
  sleep 2
done

echo "[rollback] uygulama saglikli yanit vermedi" >&2
exit 1
