#!/bin/bash
# Memasang satu uji di samping dunia percobaan, tanpa menyalakannya. Jalankan di VPS sebagai root:
#   bash pasang.sh PAKET KOMIT NAMA_UJI "--hari 280 --plafon-ae 180000 --dunia nama-1=varian@induk.sqlite" induk.sqlite=ASAL=SHA256 ...
# Tidak menyentuh pilot, /opt/first-commit-coba, bersama-1, arsipnya, atau uji lain. Dunia induk hanya disalin.
set -euo pipefail
PAKET=$1 KOMIT=$2 UJI=$3 ISI=$4
shift 4
KODE=/opt/first-commit-uji
DATA=/var/lib/first-commit-coba
RUMAH=$DATA/uji-$UJI
ORANG=firstcommit-coba
gagal() { echo "BERHENTI: $1"; exit 1; }
[ "$(id -u)" -eq 0 ] || gagal "jalankan sebagai root"
[[ "$UJI" =~ ^[a-z0-9]+$ ]] || gagal "nama uji hanya huruf kecil dan angka"
[ -z "$(systemctl list-units --state=active,activating --plain --no-legend 'first-commit-uji*')" ] || gagal "ada uji yang sedang berjalan"
[ ! -e "$RUMAH" ] || gagal "$RUMAH sudah ada, pakai nama lain"
[ $# -gt 0 ] || gagal "sebut paling sedikit satu dunia induk"
for induk in "$@"; do
  IFS='=' read -r berkas asal sha <<< "$induk"
  [[ "$berkas" =~ ^[a-z0-9-]+\.sqlite$ ]] || gagal "nama berkas induk $berkas tidak sah"
  [ "$(sha256sum "$DATA/$asal" | cut -d' ' -f1)" = "$sha" ] || gagal "$asal berbeda dari salinan yang dianalisis"
done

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
for induk in "$@"; do
  IFS='=' read -r berkas asal sha <<< "$induk"
  install -m 0600 -o "$ORANG" -g "$ORANG" "$DATA/$asal" "$RUMAH/$berkas"
  [ "$(sha256sum "$RUMAH/$berkas" | cut -d' ' -f1)" = "$sha" ] || gagal "salinan $berkas rusak"
done
echo "ISI=$ISI" > "/etc/first-commit-coba/uji-$UJI"
chmod 0644 "/etc/first-commit-coba/uji-$UJI"
install -m 0755 deploy/uji/tfc-uji /usr/local/bin/tfc-uji
install -m 0644 deploy/uji/first-commit-uji@.service /etc/systemd/system/
rm -f /etc/systemd/system/first-commit-uji.service
systemctl daemon-reload
echo "terpasang $KOMIT. Nyalakan: systemctl start first-commit-uji@$UJI"
