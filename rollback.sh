#!/usr/bin/env bash
# Kolaylik icin kok dizinde sarmalayici: asil betik scripts/rollback.sh
exec "$(dirname "$0")/scripts/rollback.sh" "$@"
