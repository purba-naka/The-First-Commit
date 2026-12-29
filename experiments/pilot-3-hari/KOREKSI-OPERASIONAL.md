# Koreksi operasional pilot tiga hari

**Baca sebelum gladi dan sebelum latihan apa pun.** Berkas ini melengkapi [rancangan.md](rancangan.md) yang terkunci di commit `cae1402e3d045e0d34989222a365a0fc35169d50` dengan program `6d177c906510beac26c06cfaa7066856a5ac08a6`.

- **Tidak diubah:** rancangan, `evaluasi.py`, program, prompt, aturan, model, seed, jadwal, kuota, alokasi, ambang dan penyebut. Hasil resmi tetap keluaran `evaluasi.py`.
- **Menggantikan:** instruksi **latihan 4** dan **latihan 6** di bawah menggantikan langkah singkat di tabel rancangan. Langkah lama untuk latihan 6 (`allow-paid --note latihan`) **tidak boleh dipakai**.
- **Memperjelas:** biaya susulan, pemantauan biaya, zona waktu backup, catatan `STOP_AT` dan bukti latihan.

Jalankan semua perintah di VPS dari **satu shell root** (`sudo -i`). Folder data dan folder uji hanya bisa dibuka root dan `firstcommit`, jadi `cd` ke sana gagal dari akun biasa. Hal yang sama berlaku untuk blok perintah di rancangan. Isi dulu:

```bash
PY=/opt/first-commit/.venv/bin/python
FC=/opt/first-commit/.venv/bin/first-commit
PILOT=/opt/first-commit/experiments/pilot-3-hari
PERIKSA="sudo -u firstcommit $PY $PILOT/periksa_ledger.py"
LEDGER=/var/lib/first-commit/private/billing.sqlite
UJI=/var/tmp
```

`periksa_ledger.py` dan `lampiran.py` hanya membaca (`mode=ro`), tidak mengubah event, tidak melepas dana, tidak menghubungi provider dan tidak mengirim ulang keputusan. Jalankan `periksa_ledger.py` pada ledger utama selalu sebagai `firstcommit`, seperti di `$PERIKSA`. SQLite membuat berkas bantu `-shm` dan `-wal` saat membaca, dan bila berkas itu milik root, layanan bisa gagal membuka ledger.

## 1. Biaya yang baru diketahui setelah timeout

Bila sebuah permintaan timeout, biayanya belum diketahui saat event dunia dicatat (`cost_ae` kosong). Penjaga mencarinya sebelum hari berikutnya, lalu ledger menyelesaikannya. `evaluasi.py` menjumlahkan biaya yang belum diketahui itu sebagai 0, dan pemeriksaan per ID-nya hanya melihat event berstatus `settled`. Contoh tiga hari, 30 permintaan masing-masing 101 Æ, satu timeout lalu ditagih 101 Æ:

```text
LULUS  tanpa jawaban <= 5%  1/30 = 3.3%
GAGAL  biaya tiap permintaan cocok  0 berbeda, 2929 dan 3030 Æ
```

Hasil resmi itu **tetap GAGAL**, karena rancangan menuntut biaya setiap permintaan di dunia sama dengan ledger. Lampiran menjelaskan selisihnya:

```text
2. Biaya yang belum diketahui saat dicatat
   dibayar susulan: 1 transaksi, 101 Æ ($0.000101)
     dunia/a01-d002-a1 hari 2: ditahan 570 Æ saat dicatat ..., final 101 Æ, id tagihan tercatat req_cos_telat, ...
4. Total
   ledger final hari 1..3: 3030 Æ ($0.003030)
   dunia saat dicatat: 2929 Æ ($0.002929)
   selisih 101 Æ, terjelaskan sebagai biaya susulan 101 Æ
   belum terjelaskan: bersih 0 Æ, mutlak per ID 0 Æ dari 0 ID
5. Sumber bukti
   konfirmasi provider per ID: belum diverifikasi ke provider
```

Yang dibedakan lampiran per ID:

| Golongan | Arti |
|---|---|
| diketahui saat dicatat | biaya ada di event dunia; nol hanya bila dilepas sebelum terkirim |
| dibayar susulan | belum diketahui saat dicatat, lalu ditagih menurut ledger |
| dibebaskan dengan bukti | belum diketahui, lalu dilepas operator dengan bukti tertulis (`reconcile --not-billed`) |
| masih menggantung | belum diketahui sampai sekarang. **Bukan nol**, nilainya ditahan |
| berbeda nominal, hilang, identitas tidak cocok, berpindah run, ganda | masalah, masing-masing satu kali |
| status akhir tidak didukung riwayat ledger | tidak dianggap terjelaskan, masuk ke sisa selisih |
| di luar hari 1–72, belum dapat dipetakan | dipisahkan, tidak dinilai |

Total seluruh run dihitung langsung dari ledger menurut `run_id`, tanpa melihat hasil pencocokan. Setiap transaksi lalu masuk tepat satu golongan, dan jumlah golongan dicocokkan dengan total itu. Contoh 40 transaksi × 199 Æ dengan satu pemilik salah:

```text
   seluruh run dunia di ledger: 7960 Æ ($0.007960) = ... (40 transaksi, dihitung langsung dari ledger)
     teratribusi ke hari dan individu, hari dinilai: 39 transaksi, 7761 Æ
     identitas bermasalah, tidak dibebankan ke individu mana pun: 1 transaksi, 199 Æ
   jumlah golongan 40 transaksi, 7960 Æ: cocok dengan total ledger
   selisih nominal seluruh run, ledger dikurangi event dunia (...): 0 Æ
   masalah identitas: 1 transaksi, 199 Æ. Selisih nominal nol tidak menghapus masalah ini
```

Transaksi dengan `run_id` lain tidak masuk total run ini dan ditampilkan di baris tersendiri.

"Mutlak per ID" menjumlahkan selisih setiap ID tanpa tanda, jadi dua kesalahan yang saling meniadakan tetap terlihat.

Untuk dibebaskan dengan bukti, evaluator resmi menghitung 0 di kedua sisi dan memberi LULUS. Buktinya hanya teks yang diketik operator, jadi lampiran menampilkannya untuk diperiksa.

**Gangguan provider** ditampilkan dengan dua penyebut, untuk hari 1–72 dan setiap blok 24 hari. Pembilangnya `rate_limited`, `unavailable` dan `unknown`. Keduanya deskriptif dan tidak mengubah rasio resmi.

| Kasus | Per kesempatan | Per percobaan akses |
|---|---|---|
| ada jawaban provider, termasuk 429, 5xx dan jawaban tidak sah | dihitung | dihitung, diterima provider |
| timeout | dihitung | dihitung, pengiriman tidak pasti. Menjadi diterima bila tagihannya kemudian tercatat |
| `belum_terkirim` | dihitung | dihitung, dipastikan belum terkirim. Event tidak membedakan sambungan gagal dari penundaan `Retry-After` |
| proses atau gateway terputus tanpa bukti kiriman | dihitung | tidak masuk rasio, jumlahnya ditampilkan sebagai ambigu beserta rasio bila ikut dihitung |
| penolakan anggaran, blok lokal, dana dilepas sebelum kirim | dihitung | bukan percobaan |
| tidur dan langkah rencana otomatis | bukan kesempatan | bukan percobaan |

Contoh 90 jawaban, 5 penolakan anggaran, 5 gangguan: `5/100 = 5,00%` per kesempatan dan `5/95 = 5,26%` per percobaan.

Lampiran tidak menentukan kelulusan. Konfirmasi provider per ID tidak tersedia tanpa jaringan. Total dicocokkan manual dengan dashboard (bagian 7).

Jalankan pada salinan backup akhir, bukan pada data produksi. Buat backup sesudah layanan dimatikan, lalu isi `BACKUP` dengan backup itu:

```bash
BACKUP=/var/backups/first-commit/NAMA_BACKUP_AKHIR
```

Blok ini membuat folder baru yang unik setiap kali dijalankan, menyalin backup lengkap beserta ledgernya, dan berhenti pada kegagalan pertama. Tempel seluruh blok sekaligus:

```bash
# EVALUASI AKHIR
(
  set -euo pipefail
  trap '[ $? = 0 ] || echo "BERHENTI: evaluasi tidak selesai, jangan pakai hasilnya" >&2' EXIT
  gagal() { echo "$*" >&2; exit 1; }
  : "${BACKUP:?belum diisi}" "${PY:?belum diisi}" "${UJI:?belum diisi}" "${PILOT:?belum diisi}"
  [[ "$BACKUP" = /* && "$UJI" = /* ]] || gagal "BACKUP dan UJI harus path lengkap"
  [ -d "$BACKUP" ] && [ ! -L "$BACKUP" ] || gagal "backup $BACKUP tidak ada"
  [ -d "$UJI" ] || gagal "folder uji $UJI tidak ada"
  [ -z "$(find "$BACKUP" -type l -print -quit)" ] || gagal "backup berisi tautan"
  PERIKSA_BACKUP='import sys, pathlib; from first_commit.backup import check_backup
i = check_backup(pathlib.Path(sys.argv[1])); lost = {"runs/pilot/world.sqlite", "private/billing.sqlite"} - set(i.files)
sys.exit(f"backup tidak lengkap: {sorted(lost)}") if lost else print("backup lengkap, dibuat", i.created_at)'
  sudo -u firstcommit "$PY" -c "$PERIKSA_BACKUP" "$BACKUP"

  KERJA=$(sudo -u firstcommit mktemp -d "$UJI/evaluasi.XXXXXXXXXX")
  [ -n "$KERJA" ] && [ -d "$KERJA" ] && [ ! -L "$KERJA" ] || gagal "folder kerja tidak terbentuk"
  sudo -u firstcommit cp -r -- "$BACKUP" "$KERJA/data"
  diff -r -- "$BACKUP" "$KERJA/data" || gagal "salinan berbeda dari backup"

  KODE=0
  sudo -u firstcommit env -C "$KERJA/data" "$PY" "$PILOT/evaluasi.py" runs/pilot private/billing.sqlite > "$KERJA/hasil-resmi.txt" || KODE=$?
  [ "$KODE" -le 1 ] && grep -q "replay identik" "$KERJA/hasil-resmi.txt" || gagal "evaluator tidak selesai, kode $KODE"
  echo "kode $KODE" >> "$KERJA/hasil-resmi.txt"
  sudo -u firstcommit env -C "$KERJA/data" "$PY" "$PILOT/lampiran.py" runs/pilot private/billing.sqlite > "$KERJA/lampiran.txt"
  echo "SELESAI: backup $BACKUP, kode resmi $KODE, hasil di $KERJA"
)
```

Kode resmi 0 berarti semua syarat di `evaluasi.py` lulus, 1 berarti ada yang gagal. Hasil hanya sah bila baris terakhir `SELESAI: …` muncul dengan nama backup yang benar.

Salinan yang sama boleh dibawa ke komputer lain tanpa jaringan. Folder itu berisi teks individu, jadi jangan diunggah ke tempat umum.

## 2. Latihan 6, menutup dan membuka pengiriman

`allow-paid --note X` menandai **semua** anomali terbuka sebagai selesai dengan catatan X, termasuk anomali yang bukan milik latihan. `stop-paid` juga tidak mengganti alasan penghentian yang sudah ada, dan `allow-paid` menghapus penghentian apa pun alasannya. Karena itu urutannya:

1. Lakukan sesudah satu hari ditutup (`journalctl` menampilkan `hari N · …`).
2. Periksa keadaan awal:

   ```bash
   $PERIKSA $LEDGER --tahap sebelum
   ```

   Lanjut hanya bila tertulis `penghentian tidak ada`, `belum jelas 0`, `anomali 0 terbuka`, `audit bersih` dan `AMAN`. Bila ada yang lain, **tunda latihan**, biarkan penghentian atau anomali itu, dan catat.
3. Tutup, lalu catat waktu UTC dan jumlah transaksi:

   ```bash
   sudo tfc stop-paid --reason latihan
   date -u
   $PERIKSA $LEDGER        # catat baris "transaksi N"
   ```

   Keluaran harus tepat `pengiriman berbayar: berhenti, latihan`. Bila alasan lain yang tampil, ada penghentian lama: **jangan** jalankan `allow-paid`. Hentikan latihan dan periksa.
4. Pastikan pengiriman tertahan. Tunggu sampai lewat jadwal hari berikutnya ditambah beberapa menit. `journalctl -u first-commit` harus menulis `pengiriman berhenti: latihan`, dan jumlah transaksi tetap N.
5. Sebelum membuka:

   ```bash
   $PERIKSA $LEDGER --tahap buka --kiriman N
   ```

   Baca setiap baris, jangan hanya kode keluarnya. Buka hanya bila penghentiannya `'latihan'`, tidak ada biaya belum jelas, anomali atau masalah audit, transaksi tetap N, dan tertulis `AMAN`. Periksa juga `journalctl` sejak langkah 3: bila provider meminta berhenti saat latihan, alasan di ledger tetap `latihan` dan tidak menampakkannya. Bila ragu, biarkan tertutup untuk pemeriksaan operator. Pergeseran jadwal akibat latihan ini dicatat menurut bagian 6.
6. Buka **tanpa** `--note`:

   ```bash
   sudo tfc allow-paid
   ```

   Keluaran harus `pengiriman berbayar: diizinkan`. Bila `gagal: masih ada anomali …`, jangan ulangi dengan catatan generik. Biarkan tertutup dan periksa anomali itu.
7. Setelah hari berikutnya ditutup, `permintaan` di `journalctl` paling banyak 10, dan transaksi bertambah sebanyak itu. Pada evaluasi akhir, `tidak ada permintaan ganda` harus lulus.

`check` hanya ringkasan. Kode keluarnya 0 walaupun isinya menyatakan belum siap, jadi tidak dipakai sebagai bukti.

Latihan 6 tidak bisa digladikan dengan mode fixture. Bukti offline-nya: `uv run --frozen python -m pytest -q tests/test_pilot_koreksi.py -k drill_6`.

## 3. Latihan 4, ledger hilang pada salinan

Ledger **tidak pernah dihapus** dalam latihan ini. Keadaan "ledger hilang" dibuat dengan menyalin dunianya saja ke folder baru. Langkah hapus di tabel rancangan tidak dipakai.

Dunia fixture bisa dibackup tanpa ledger live, jadi latihan ini **tidak bermakna pada gladi fixture**. Pakai backup lengkap dari latihan 3, dan lakukan sesudah satu hari ditutup:

```bash
BACKUP=/var/backups/first-commit/latihan-d20
```

Tempel seluruh blok sekaligus. Blok berhenti pada kegagalan pertama, tidak pernah berpindah folder, dan setiap perintah memakai path lengkap atau folder kerja yang disebut langsung (`env -C`). Bila folder itu tidak ada, perintahnya tidak dijalankan.

```bash
# LATIHAN 4
(
  set -euo pipefail
  trap '[ $? = 0 ] || echo "BERHENTI: latihan 4 tidak sah" >&2' EXIT
  gagal() { echo "$*" >&2; exit 1; }
  : "${BACKUP:?belum diisi}" "${PY:?belum diisi}" "${FC:?belum diisi}" "${UJI:?belum diisi}" "${PERIKSA:?belum diisi}" "${LEDGER:?belum diisi}"
  [[ "$BACKUP" = /* && "$UJI" = /* ]] || gagal "BACKUP dan UJI harus path lengkap"
  [ -d "$BACKUP/runs/pilot" ] && [ ! -L "$BACKUP" ] && [ ! -L "$BACKUP/runs" ] || gagal "tidak ada runs/pilot di backup $BACKUP"
  [ -d "$UJI" ] || gagal "folder uji $UJI tidak ada"
  [ -z "$(find "$BACKUP" -type l -print -quit)" ] || gagal "backup berisi tautan"
  PERIKSA_BACKUP='import sys, pathlib; from first_commit.backup import check_backup
i = check_backup(pathlib.Path(sys.argv[1])); lost = {"runs/pilot/world.sqlite", "private/billing.sqlite"} - set(i.files)
sys.exit(f"backup tidak lengkap: {sorted(lost)}") if lost else print("backup lengkap, dibuat", i.created_at)'
  sudo -u firstcommit "$PY" -c "$PERIKSA_BACKUP" "$BACKUP"
  SEBELUM=$($PERIKSA "$LEDGER" | grep '^transaksi')

  KERJA=$(sudo -u firstcommit mktemp -d "$UJI/latihan4.XXXXXXXXXX")
  [ -n "$KERJA" ] && [ -d "$KERJA" ] && [ ! -L "$KERJA" ] || gagal "folder kerja tidak terbentuk"
  sudo -u firstcommit mkdir "$KERJA/runs"
  sudo -u firstcommit cp -r -- "$BACKUP/runs/pilot" "$KERJA/runs/pilot"
  diff -r -- "$BACKUP/runs/pilot" "$KERJA/runs/pilot" || gagal "salinan berbeda dari backup"
  [ -s "$KERJA/runs/pilot/world.sqlite" ] || gagal "salinan tidak memuat dunia"
  [ "$(ls -A "$KERJA")" = runs ] || gagal "folder kerja berisi selain runs"

  HASIL=$(sudo -u firstcommit env -C "$KERJA" "$FC" check 2>&1)
  echo "$HASIL"
  grep -q "jalankan mode offline saja" <<< "$HASIL" || gagal "check tidak menolak mode live"
  grep -qE "ledger hilang atau tertinggal: [1-9][0-9]* permintaan pilot tidak ada di ledger" <<< "$HASIL" || gagal "check tidak menyebut ledger hilang"

  KODE=0
  HASIL=$(sudo -u firstcommit env -C "$KERJA" "$FC" backup --to "$KERJA/hasil-backup" 2>&1) || KODE=$?
  echo "$HASIL"
  [ "$KODE" = 1 ] || gagal "backup keluar dengan kode $KODE, seharusnya 1"
  grep -q "ledger hilang atau tertinggal" <<< "$HASIL" || gagal "backup ditolak karena alasan lain"
  [ ! -e "$KERJA/hasil-backup" ] && [ ! -e "$KERJA/hasil-backup.sebagian" ] || gagal "backup terlanjur dipublikasikan"
  [ ! -e "$KERJA/private" ] || gagal "ledger baru muncul di salinan"

  SESUDAH=$($PERIKSA "$LEDGER" | grep '^transaksi')
  [ "$SEBELUM" = "$SESUDAH" ] || gagal "ledger utama berubah dari $SEBELUM menjadi $SESUDAH, ulangi sesudah hari ditutup"
  echo "LULUS latihan 4: ledger utama tetap ($SESUDAH), salinan di $KERJA"
)
```

Latihan lulus hanya bila baris terakhir `LULUS latihan 4: …`. Jumlah permintaan yang disebut `check` harus sama dengan jumlah permintaan dunia pada backup itu.

- Jangan memakai `tfc` untuk salinan. Wrapper itu selalu berpindah ke folder produksi.
- Jangan menjalankan `keep` pada salinan.
- Setiap latihan membuat folder baru, jadi folder lama tidak perlu dihapus untuk mengulang. Penghapusan bukan bagian latihan. Folder itu berisi teks individu dan hanya bisa dibuka `firstcommit` dan root.

Blok ini diuji apa adanya: `uv run --frozen python -m pytest -q tests/test_pilot_koreksi.py -k "drill_4 or final_evaluation"`.

## 4. Biaya: empat angka yang berbeda

| Angka | Siapa yang menegakkan | Arti dalam pilot |
|---|---|---|
| 7.200 panggilan per siklus | ledger, otomatis | kuota satu siklus 30 hari. Pilot tidak akan mendekatinya |
| 720 kesempatan | aturan dunia | paling banyak 10 per hari × 72 hari. Permintaan tidak dikirim ulang, jadi POST ≤ kesempatan |
| berhenti bila biaya > $0,50 | **operator, manual** | tidak ada penghentian otomatis pada angka ini |
| spend limit $2 | CosmosIn, pada key VPS | batas terakhir bila semua yang lain gagal |

Batas otomatis lain yang sudah ada di program terkunci, terbukti di `test_the_life_pool_bounds_spending_in_the_pilot_window`. Ini berlaku bila siklus ledger dimulai saat dunia pilot dibuat, artinya ledger VPS masih baru.

| Sampai | Jatah individu (masing-masing) | Total 10 individu | Pool life |
|---|---:|---:|---:|
| t0 + 24 jam | 6.666 Æ | 66.660 Æ | 80.000 Æ |
| t0 + 48 jam | 13.333 Æ | 133.330 Æ | 160.000 Æ |
| t0 + 72 jam | 20.000 Æ | 200.000 Æ | 240.000 Æ |
| t0 + 96 jam | 26.666 Æ | 266.660 Æ | 320.000 Æ |

- **Batas jatah:** penjaga menunggu atau keputusan tertunda bila jatah tidak cukup, jadi lewat dunia pilot biaya tercatat tidak bisa melewati sekitar $0,27 sebelum t0 + 96 jam. Itu bukan penghentian $0,50, dan tidak mencakup pemakaian key di luar ledger ini.
- **Sudah dilepas:** periksa baris `pool life sudah dilepas` pada `$PERIKSA $LEDGER`. Bila siklus sudah dimulai sebelum t0, angkanya lebih besar dan tabel ini tidak berlaku.
- **Risiko yang tidak diubah:** 20.000 Æ per individu untuk 72 keputusan berarti rata-rata paling banyak sekitar 277 Æ per permintaan, termasuk ruang reservasi sekitar 500–800 Æ. Observasi 30 hari mencapai 199 Æ pada hari 21–30 dan terus naik. Bila biayanya naik lebih jauh, `tertunda ≤ 5%` bisa gagal. Menunggu jatah bukan alasan perpanjangan.

Pemantauan:

1. Jalankan `$PERIKSA $LEDGER` atau `sudo tfc billing --live` paling lambat setiap 12 jam, dan pada setiap latihan. Catat `final` dan `ditahan`.
2. Bandingkan dengan dashboard CosmosIn sekali sehari.
3. Bila `final + ditahan` melewati 500.000 Æ ($0,50), matikan layanan (`sudo systemctl stop first-commit`) sesuai rancangan.
4. Bila pemantauan terputus (operator tidak bisa masuk, dashboard tidak tersedia), tidak ada yang menghentikan pada $0,50. Yang tetap berlaku hanya batas di atas, `STOP_AT`, batas dunia $2 dan spend limit $2. Catat lamanya terputus. Begitu tersambung lagi, periksa biaya dulu sebelum langkah lain. Bila kamu tahu tidak akan bisa memantau lebih dari 12 jam, pilihannya menerima batas di atas atau mematikan layanan. Operator yang tidak bisa memantau **bukan** alasan perpanjangan menurut rancangan, jadi hari yang hilang karenanya tidak diganti.

## 5. Zona waktu backup

`OnCalendar=*-*-* 03:20:00` memakai **zona waktu lokal server**, bukan selalu UTC. Pada Ubuntu 24.04 di kontainer uji (zona `UTC`), jadwal berikutnya `03:20:00 UTC`. Dengan `TZ=Asia/Jakarta`, jadwal yang sama jatuh pada `20:20:00 UTC`.

```bash
timedatectl show -p Timezone --value
systemctl list-timers first-commit-backup.timer --no-pager
systemd-analyze calendar '*-*-* 03:20:00'     # lihat baris "(in UTC)" bila zonanya bukan UTC
```

Larangan `t0` antara 03:20 dan 04:00 UTC di rancangan hanya tepat bila zonanya `UTC` atau `Etc/UTC`. Bila tidak, hindari `t0` dalam 40 menit sesudah waktu backup menurut baris `(in UTC)`. Jangan mengubah berkas timer selama pilot. Ditambah `RandomizedDelaySec=10m` dan penungguan kunci sampai 10 menit, backup bisa baru mulai menyalin sekitar 20 menit sesudah jadwal. Jarak 40 menit memberi ruang untuk itu.

## 6. Jadwal dan STOP_AT

Tidak berubah dari rancangan: `STOP_AT = t0 + 71 jam 30 menit` dan batas terakhir `t0 + 96 jam`. Sebelum mengubah `STOP_AT`, tulis catatan ini dulu:

```text
perpanjangan ke-K
waktu dicatat (UTC):
penyebab gangguan yang diizinkan: server/layanan mati | jaringan/provider | latihan No | pemeriksaan anomali
bukti: potongan journalctl -u first-commit (waktu awal dan akhir)
pergeseran: X menit (dihitung dari jadwal hari yang tertunda)
STOP_AT lama -> baru:
masih <= t0 + 96 jam: ya/tidak
```

Menunggu jatah, kuota, energi individu dan jawaban tidak sah tidak boleh menjadi alasan.

## 7. Bukti manual yang dikumpulkan

Untuk setiap latihan catat: waktu UTC mulai dan selesai, perintah persis, keluaran, hari terakhir yang ditutup sebelum dan sesudah (`sudo tfc keep --status --name pilot`), jumlah transaksi sebelum dan sesudah (`$PERIKSA $LEDGER`), potongan `journalctl`, hasil terhadap kolom "Lulus bila", dan pergeseran jadwal.

| No | Bukti tambahan |
|---:|---|
| 1 | `next_at` sesudah restart tidak lebih awal dari sebelumnya |
| 2 | sesudah SIGKILL, `journalctl` menulis `dilanjutkan setelah terputus`, transaksi hari itu ≤ 10, tidak ada ID ganda |
| 3 | keluaran `restore-backup` tanpa `PARSIAL` atau `PERINGATAN`, `replay --run pilot` identik |
| 4 | bagian 3 di atas |
| 5 | `systemctl status first-commit` aktif sesudah reboot, `uptime`, hari berikutnya ditutup |
| 6 | bagian 2 di atas, termasuk keluaran `--tahap sebelum` dan `--tahap buka` |
| 7 | transaksi tetap selama jeda, `dijeda operator` di `journalctl` |
| 8 | daftar `/var/backups/first-commit`, tiga backup dalam masa pilot, masing-masing dipulihkan ke folder sementara terpisah dengan hasil seperti latihan 3 |

Pencocokan tagihan provider sesudah pilot:

1. Catat total dashboard CosmosIn untuk key VPS, dari `t0` sampai layanan dimatikan, beserta jam pengambilannya.
2. `sudo tfc billing --live --invoice-usd NOMINAL`. Baris `faktur … selisih …` adalah perbandingan total.
3. Pada lampiran, setiap ID tetap berstatus `belum diverifikasi ke provider`, kecuali kamu mencocokkan ID itu sendiri di dashboard. Tulis ID yang dicocokkan dan hasilnya. Jangan mengisi angka dari ledger lalu menyebutnya cocok dengan ledger.
4. Selisih total yang tidak dijelaskan lampiran dilaporkan apa adanya.

## 8. Kesiapan

| Tahap | Status |
|---|---|
| Gladi offline (tes, fixture, provider tiruan) | siap |
| Gladi di VPS tanpa biaya | belum dilakukan |
| Pilot berbayar | **belum diizinkan**. Butuh VPS, key khusus dengan spend limit $2 yang diisi pemilik, `preflight --keep --name pilot` berkode 0, dan izin eksplisit pemilik |

## 9. Keterbatasan

- Lampiran tidak bisa membuktikan tagihan per ID tanpa provider. Bukti susulan hanyalah id tagihan yang dicatat ledger saat rekonsiliasi.
- Bukti "dibebaskan" hanya teks operator.
- Batas biaya di bagian 4 bergantung pada siklus ledger yang mulai pada t0, dan tidak mencakup pemakaian key yang sama di tempat lain.
- Pemeriksaan ledger tetap tidak mendeteksi ledger dan dunia yang dikembalikan bersamaan ke keadaan lama.
