#!/usr/bin/env bash
# Konteyner giris betigi: migration'lari uygular, sonra web ya da worker baslatir.
set -euo pipefail

bekle_postgres() {
  echo "[giris] postgres bekleniyor..."
  python - <<'PY'
import os, socket, sys, time
sunucu = os.getenv("POSTGRES_HOST", "postgres")
port = int(os.getenv("POSTGRES_PORT", "5432"))
for _ in range(60):
    try:
        with socket.create_connection((sunucu, port), timeout=2):
            print("[giris] postgres hazir")
            sys.exit(0)
    except OSError:
        time.sleep(1)
print("[giris] postgres hazir degil", file=sys.stderr)
sys.exit(1)
PY
}

case "${1:-web}" in
  web)
    bekle_postgres
    echo "[giris] migration'lar uygulaniyor"
    alembic upgrade head
    if [ "${SEED_CALISTIR:-1}" = "1" ]; then
      echo "[giris] ornek veri yukleniyor"
      python -m app.seed || echo "[giris] seed atlandi"
    fi
    exec gunicorn app.main:uygulama \
      --worker-class uvicorn.workers.UvicornWorker \
      --workers "${WEB_ISCI_SAYISI:-2}" \
      --bind 0.0.0.0:8000 \
      --timeout "${WEB_ZAMAN_ASIMI_SN:-60}" \
      --access-logfile - --error-logfile - --log-level info
    ;;
  worker)
    bekle_postgres
    echo "[giris] worker baslatiliyor"
    exec python -m app.worker
    ;;
  seed)
    bekle_postgres
    exec python -m app.seed
    ;;
  migrate)
    bekle_postgres
    exec alembic upgrade head
    ;;
  *)
    exec "$@"
    ;;
esac
