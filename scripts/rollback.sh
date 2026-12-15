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

# 1) Once imajlarin varligi dogrulanir. Bu adim .env'e DOKUNMADAN yapilir:
#    olmayan bir etikete donmeye calisirken yapilandirma bozulmasin.
echo "[rollback] imajlar dogrulaniyor"
for imaj in "$WEB_IMAJ" "$VISION_IMAJ"; do
  if docker image inspect "$imaj" > /dev/null 2>&1; then
    echo "[rollback]   $imaj (yerelde var)"
  elif docker pull "$imaj" > /dev/null 2>&1; then
    echo "[rollback]   $imaj (cekildi)"
  else
    echo "[rollback] HATA: $imaj bulunamadi; hicbir sey degistirilmedi" >&2
    echo "[rollback] kullanilabilir etiketler icin: docker image ls '${DEPO}-web'" >&2
    exit 1
  fi
done

# 2) Imajlar hazir; .env guncellenir. Hata olursa eski haline donulur.
if [ -f .env ]; then
  cp .env .env.yedek
  temizle() {
    if [ -f .env.yedek ]; then
      echo "[rollback] .env eski haline donduruldu" >&2
      mv .env.yedek .env
    fi
  }
  trap temizle EXIT
  grep -v -E '^(SURUM|WEB_IMAJ|VISION_IMAJ)=' .env > .env.gecici || true
  {
    echo "SURUM=$SURUM"
    echo "WEB_IMAJ=$WEB_IMAJ"
    echo "VISION_IMAJ=$VISION_IMAJ"
  } >> .env.gecici
  mv .env.gecici .env
fi

echo "[rollback] servisler yeniden olusturuluyor"
docker compose up -d --no-build web worker vision nginx

# Saglik adresi: HTTPS katmani aciksa 80 portu 443'e yonlendirir, bu yuzden
# once duz HTTP, sonra HTTPS denenir (-k: kendi imzaladigimiz sertifika da olabilir).
# SAGLIK_ADRESI ile elle de verilebilir.
if [ -n "${SAGLIK_ADRESI:-}" ]; then
  ADRESLER="$SAGLIK_ADRESI"
else
  ADRESLER="http://localhost:${HTTP_PORT:-${NGINX_PORT:-80}}/saglik https://localhost:${HTTPS_PORT:-443}/saglik"
fi

echo "[rollback] saglik bekleniyor (surum $ETIKET dogrulanacak)"
for _ in $(seq 1 60); do
  for adres in $ADRESLER; do
    YANIT="$(curl -fsSk --max-time 5 "$adres" 2>/dev/null || true)"
    case "$YANIT" in
      *"\"surum\":\"$ETIKET\""*)
        echo "[rollback] tamam; $adres yaniti:"
        echo "$YANIT"
        rm -f .env.yedek
        trap - EXIT
        exit 0
        ;;
    esac
  done
  sleep 2
done

echo "[rollback] $ETIKET surumu saglikli yanit vermedi" >&2
echo "[rollback] son durum:" >&2
docker compose ps >&2
exit 1
