#!/bin/bash
# Memasang satu uji di samping dunia percobaan, tanpa menyalakannya. Jalankan di VPS sebagai root:
#   bash pasang.sh PAKET KOMIT SHA_INDUK NAMA_UJI "--hari 280 --plafon-ae 180000 --dunia nama-1=varian"
# Tidak menyentuh pilot, /opt/first-commit-coba, bersama-1, arsipnya, atau uji lain. Dunia bersama-1 hanya disalin.
set -euo pipefail
PAKET=$1 KOMIT=$2 SHA=$3 UJI=$4 ISI=$5
KODE=/opt/first-commit-uji
DATA=/var/lib/first-commit-coba
RUMAH=$DATA/uji-$UJI
ORANG=firstcommit-coba
gagal() { echo "BERHENTI: $1"; exit 1; }
[ "$(id -u)" -eq 0 ] || gagal "jalankan sebagai root"
[[ "$UJI" =~ ^[a-z0-9]+$ ]] || gagal "nama uji hanya huruf kecil dan angka"
[ -z "$(systemctl list-units --state=active,activating --plain --no-legend 'first-commit-uji*')" ] || gagal "ada uji yang sedang berjalan"
[ ! -e "$RUMAH" ] || gagal "$RUMAH sudah ada, pakai nama lain"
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
install -m 0600 -o "$ORANG" -g "$ORANG" "$DATA/runs/bersama-1/world.sqlite" "$RUMAH/induk.sqlite"
[ "$(sha256sum "$RUMAH/induk.sqlite" | cut -d' ' -f1)" = "$SHA" ] || gagal "salinan induk rusak"
echo "ISI=$ISI" > "/etc/first-commit-coba/uji-$UJI"
chmod 0644 "/etc/first-commit-coba/uji-$UJI"
install -m 0755 deploy/uji/tfc-uji /usr/local/bin/tfc-uji
install -m 0644 deploy/uji/first-commit-uji@.service /etc/systemd/system/
rm -f /etc/systemd/system/first-commit-uji.service
systemctl daemon-reload
echo "terpasang $KOMIT. Nyalakan: systemctl start first-commit-uji@$UJI"
