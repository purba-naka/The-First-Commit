#!/bin/bash
# Memasang dunia uji coretan di samping dunia percobaan. Jalankan di VPS sebagai root: bash pasang.sh PAKET KOMIT SHA_INDUK
# Tidak menyentuh pilot, /opt/first-commit-coba, bersama-1 atau arsipnya. Dunia bersama-1 hanya disalin.
set -euo pipefail
PAKET=$1 KOMIT=$2 SHA=$3
KODE=/opt/first-commit-uji
DATA=/var/lib/first-commit-coba
RUMAH=$DATA/uji-coretan
ORANG=firstcommit-coba
gagal() { echo "BERHENTI: $1"; exit 1; }
[ "$(id -u)" -eq 0 ] || gagal "jalankan sebagai root"
[ "$(systemctl is-active first-commit-uji || true)" != active ] || gagal "uji sedang berjalan"
[ "$(sha256sum "$DATA/runs/bersama-1/world.sqlite" | cut -d' ' -f1)" = "$SHA" ] || gagal "bersama-1 berbeda dari salinan yang dianalisis"

umask 022
[ -d "$KODE/.git" ] || git init -q "$KODE"
export GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory GIT_CONFIG_VALUE_0=$KODE
git -C "$KODE" fetch -q "$PAKET" HEAD
[ "$(git -C "$KODE" rev-parse FETCH_HEAD)" = "$KOMIT" ] || gagal "isi paket bukan $KOMIT"
git -C "$KODE" checkout -q --detach "$KOMIT"
cd "$KODE"
UV_PYTHON_INSTALL_DIR="$KODE/.python" uv sync --frozen --no-dev --python 3.12
chmod -R go+rX "$KODE"

install -d -m 0700 -o "$ORANG" -g "$ORANG" "$RUMAH"
[ -f "$RUMAH/induk.sqlite" ] || install -m 0600 -o "$ORANG" -g "$ORANG" "$DATA/runs/bersama-1/world.sqlite" "$RUMAH/induk.sqlite"
[ "$(sha256sum "$RUMAH/induk.sqlite" | cut -d' ' -f1)" = "$SHA" ] || gagal "salinan induk rusak"
install -m 0755 deploy/uji/tfc-uji /usr/local/bin/tfc-uji
install -m 0644 deploy/uji/first-commit-uji.service /etc/systemd/system/
systemctl daemon-reload
echo "terpasang $KOMIT. Nyalakan: systemctl start first-commit-uji"
