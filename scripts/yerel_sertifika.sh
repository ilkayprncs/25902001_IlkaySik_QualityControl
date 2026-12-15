#!/usr/bin/env bash
# Yerel denemede HTTPS'i calistirmak icin kendi imzaladigimiz sertifika uretir.
# Gercek sunucuda bu betik KULLANILMAZ; orada Let's Encrypt sertifikasi alinir
# (bkz. compose.https.yaml basindaki aciklama).
#
# Kullanim: ./scripts/yerel_sertifika.sh [alan_adi]      (varsayilan: localhost)
set -euo pipefail

ALAN="${1:-localhost}"
PROJE="${COMPOSE_PROJECT_NAME:-$(basename "$(cd "$(dirname "$0")/.." && pwd)")}"
HACIM="${PROJE}_certbot_sertifika"

echo "[sertifika] alan adi: $ALAN"
echo "[sertifika] hacim:    $HACIM"
docker volume create "$HACIM" > /dev/null

docker run --rm -v "$HACIM":/etc/letsencrypt python:3.12-slim sh -c "
  set -eu
  DIZIN=/etc/letsencrypt/live/$ALAN
  mkdir -p \"\$DIZIN\"
  openssl req -x509 -nodes -newkey rsa:2048 -days 365 \
    -keyout \"\$DIZIN/privkey.pem\" \
    -out \"\$DIZIN/fullchain.pem\" \
    -subj '/CN=$ALAN' \
    -addext 'subjectAltName=DNS:$ALAN,DNS:localhost,IP:127.0.0.1' 2>/dev/null
  chmod 644 \"\$DIZIN/privkey.pem\" \"\$DIZIN/fullchain.pem\"
  echo \"[sertifika] uretildi: \$DIZIN\"
"

cat <<BILGI

Hazir. Simdi HTTPS katmaniyla baslatin:

  ALAN_ADI=$ALAN docker compose -f compose.yaml -f compose.https.yaml up -d

Tarayici bu sertifikaya "guvenilmiyor" uyarisi verir; kendi imzaladigimiz
icin normaldir. Gercek sunucuda Let's Encrypt sertifikasi kullanilir.
BILGI
