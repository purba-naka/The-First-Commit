#!/bin/bash
# Menyimpan salinan harian dan membuang yang lebih tua dari tujuh terakhir. Salinan baru harus jadi dulu.
set -euo pipefail
CADANG=/var/backups/first-commit
BARU="$CADANG/$(date -u +%Y%m%dT%H%M%SZ)"
/opt/first-commit/.venv/bin/first-commit backup --to "$BARU"
find "$CADANG" -mindepth 1 -maxdepth 1 -type d -name '20*Z' | sort | head -n -7 | xargs -r rm -rf --
