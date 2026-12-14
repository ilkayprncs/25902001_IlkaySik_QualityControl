#!/usr/bin/env bash
# Veritabani yedegi alir: ./scripts/yedekle.sh [hedef_dizin]
set -euo pipefail
cd "$(dirname "$0")/.."

[ -f .env ] && set -a && . ./.env && set +a

HEDEF="${1:-./yedekler}"
KULLANICI="${POSTGRES_USER:-kkontrol}"
VERITABANI="${POSTGRES_DB:-kkontrol}"
mkdir -p "$HEDEF"

DAMGA="$(date +%Y%m%d-%H%M%S)"
DOSYA="$HEDEF/yedek-$DAMGA.sql.gz"

echo "[yedek] pg_dump calisiyor -> $DOSYA"
docker compose exec -T postgres \
  pg_dump -U "$KULLANICI" -d "$VERITABANI" --clean --if-exists \
  | gzip > "$DOSYA"

ln -sf "$(basename "$DOSYA")" "$HEDEF/son-yedek.sql.gz"
echo "[yedek] tamam: $DOSYA ($(du -h "$DOSYA" | cut -f1))"
