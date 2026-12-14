#!/usr/bin/env bash
# Yedegi geri yukler: ./scripts/geri_yukle.sh [yedek_dosyasi]
# Dosya verilmezse ./yedekler/son-yedek.sql.gz kullanilir.
set -euo pipefail
cd "$(dirname "$0")/.."

[ -f .env ] && set -a && . ./.env && set +a

DOSYA="${1:-./yedekler/son-yedek.sql.gz}"
KULLANICI="${POSTGRES_USER:-kkontrol}"
VERITABANI="${POSTGRES_DB:-kkontrol}"

if [ ! -f "$DOSYA" ]; then
  echo "[geri yukle] yedek dosyasi bulunamadi: $DOSYA" >&2
  exit 1
fi

echo "[geri yukle] $DOSYA geri yukleniyor"
if [ "${DOSYA##*.}" = "gz" ]; then
  gunzip -c "$DOSYA" | docker compose exec -T postgres psql -U "$KULLANICI" -d "$VERITABANI" -v ON_ERROR_STOP=0
else
  docker compose exec -T postgres psql -U "$KULLANICI" -d "$VERITABANI" -v ON_ERROR_STOP=0 < "$DOSYA"
fi

echo "[geri yukle] web ve worker yeniden baslatiliyor"
docker compose restart web worker >/dev/null
echo "[geri yukle] tamam"
