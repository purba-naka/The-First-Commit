#!/bin/bash
# Memasang dunia percobaan di samping pilot. Jalankan: sudo bash /opt/first-commit-coba/deploy/coba/pasang.sh
# Tidak menyentuh /opt/first-commit, layanan first-commit, ledger atau pengaturannya. Tidak menyalakan pengiriman.
set -euo pipefail

KODE=$(cd "$(dirname "$0")/../.." && pwd)
DATA=/var/lib/first-commit-coba
ATUR=/etc/first-commit-coba
ORANG=firstcommit-coba

[ "$(id -u)" -eq 0 ] || { echo "jalankan dengan sudo"; exit 1; }
[ "$KODE" = /opt/first-commit-coba ] || { echo "taruh kode di /opt/first-commit-coba, sekarang di $KODE"; exit 1; }
command -v uv > /dev/null || { echo "uv belum terpasang"; exit 1; }

id "$ORANG" > /dev/null 2>&1 || useradd --system --user-group --home-dir "$DATA" --shell /usr/sbin/nologin "$ORANG"
install -d -m 0700 -o "$ORANG" -g "$ORANG" "$DATA"
install -d -m 0750 -o root -g "$ORANG" "$ATUR"
[ -f "$ATUR/env" ] || install -m 0640 -o root -g "$ORANG" "$KODE/deploy/coba/env.example" "$ATUR/env"

[ -f "$ATUR/nama" ] || echo "NAMA=coba-$(date -u +%Y%m%d-%H%M)" > "$ATUR/nama"

cd "$KODE"
UV_PYTHON_INSTALL_DIR="$KODE/.python" uv sync --frozen --no-dev --python 3.12
chmod -R go+rX "$KODE"
install -m 0755 deploy/coba/tfc-coba /usr/local/bin/tfc-coba
install -m 0644 deploy/coba/first-commit-coba.service /etc/systemd/system/
systemctl daemon-reload
echo "Terpasang. Isi $ATUR/env, lalu: sudo tfc-coba preflight --keep --name coba"
