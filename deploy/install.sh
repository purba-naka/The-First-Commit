#!/bin/bash
# Memasang The First Commit di Ubuntu. Jalankan dari folder kode: sudo bash deploy/install.sh
# Aman dijalankan ulang untuk memperbarui. Tidak pernah menyalakan mode berbayar dan tidak menimpa pengaturan.
set -euo pipefail

KODE=$(cd "$(dirname "$0")/.." && pwd)
DATA=/var/lib/first-commit
ATUR=/etc/first-commit
CADANG=/var/backups/first-commit
ORANG=firstcommit

[ "$(id -u)" -eq 0 ] || { echo "jalankan dengan sudo"; exit 1; }
[ "$KODE" = /opt/first-commit ] || { echo "taruh kode di /opt/first-commit, sekarang di $KODE"; exit 1; }

if ! command -v uv > /dev/null; then
  command -v curl > /dev/null || { apt-get update -q && apt-get install -yq curl ca-certificates; }
  curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR=/usr/local/bin INSTALLER_NO_MODIFY_PATH=1 sh
fi

id "$ORANG" > /dev/null 2>&1 || useradd --system --home-dir "$DATA" --shell /usr/sbin/nologin "$ORANG"
install -d -m 0700 -o "$ORANG" -g "$ORANG" "$DATA" "$CADANG"
install -d -m 0750 -o root -g "$ORANG" "$ATUR"
[ -f "$ATUR/env" ] || install -m 0640 -o root -g "$ORANG" "$KODE/deploy/env.example" "$ATUR/env"

cd "$KODE"
UV_PYTHON_INSTALL_DIR="$KODE/.python" uv sync --frozen --no-dev --python 3.12
chmod -R go+rX "$KODE"

install -m 0755 deploy/tfc /usr/local/bin/tfc
install -m 0644 deploy/first-commit.service deploy/first-commit-backup.service deploy/first-commit-backup.timer /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now first-commit-backup.timer
if systemctl is-active --quiet first-commit; then systemctl restart first-commit; fi

echo
echo "Terpasang. Langkah berikutnya:"
echo "  1. Coba tanpa biaya : sudo tfc keep --mode fixture --name latihan --minutes-per-day 0.1"
echo "  2. Isi pengaturan   : sudo nano $ATUR/env"
echo "  3. Periksa          : sudo tfc preflight --keep --name dunia"
echo "  4. Mulai dunia      : sudo systemctl enable --now first-commit"
