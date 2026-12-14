#!/usr/bin/env bash
# Kolaylik icin kok dizinde sarmalayici: asil betik scripts/yedekle.sh
exec "$(dirname "$0")/scripts/yedekle.sh" "$@"
