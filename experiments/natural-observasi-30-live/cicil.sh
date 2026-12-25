#!/bin/bash
# Memajukan observasi satu hari simulasi setiap kali jatah harian nyata cukup. Aman dijalankan ulang bila terputus.
set -u
cd "$(dirname "$0")/../.." || exit 1
export FIRST_COMMIT_LIVE=on FIRST_COMMIT_RUN_CAP_CALLS=300 FIRST_COMMIT_RUN_CAP_USD=0.05
E=.venv/Scripts/first-commit.exe
NAMA=runs/observasi-30.txt
CATATAN=runs/observasi-30.log
BUTUH=2500

catat() { echo "$(date -u +%FT%TZ) $*" | tee -a "$CATATAN"; }
jatah() { "$E" billing --live | awk '/^pool +life/ {print $NF}'; }

while true; do
  sisa=$(jatah)
  if ! [[ "$sisa" =~ ^[0-9]+$ ]]; then catat "berhenti: jatah tidak terbaca"; exit 1; fi
  if [ "$sisa" -lt "$BUTUH" ]; then sleep 120; continue; fi
  if ! "$E" check > /dev/null || ! "$E" check | grep -q "^siap live"; then catat "berhenti: ledger belum bersih"; exit 1; fi
  if [ -s "$NAMA" ]; then
    hasil=$("$E" step-day --run "$(cat "$NAMA")" 2>&1) || { catat "berhenti: $hasil"; exit 1; }
  else
    hasil=$("$E" run --world natural --guidance observe --mode live --prompt alam-id-4 --seed 46 --days 30 --until 1 --seconds-per-day 0 2>&1)
    kode=$?
    echo "$hasil" | awk '/^run / {print $2}' > "$NAMA"
    [ $kode -eq 0 ] || { catat "berhenti: $hasil"; exit 1; }
  fi
  hari=$(echo "$hasil" | grep -oE "^hari [0-9]+" | grep -oE "[0-9]+")
  kesempatan=$(echo "$hasil" | grep -oE "kesempatan [0-9]+" | grep -oE "[0-9]+")
  sah=$(echo "$hasil" | grep -oE "keputusan sah [0-9]+" | grep -oE "[0-9]+")
  catat "hari $hari · $(echo "$hasil" | grep "^catatan status") · jatah $(jatah) Æ"
  if [ "$hari" -eq 5 ] && [ $((sah * 100)) -lt $((kesempatan * 80)) ]; then catat "berhenti: jawaban sah di bawah 80%"; exit 1; fi
  if [ "$hari" -ge 30 ]; then catat "selesai"; exit 0; fi
done
