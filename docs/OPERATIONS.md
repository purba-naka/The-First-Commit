# Panduan operasi

Panduan ini untuk satu komputer. Semua perintah dijalankan dari folder proyek dengan `uv run first-commit ...`. Mode contoh dan replay tidak pernah memakai uang.

Jalur yang bisa ditagih hanya ini, dan semuanya butuh sakelar live menyala:

| Perintah | Pengaman tambahan |
|---|---|
| `run --mode live`, `resume` atau `step-day` pada run live | Batas run dan batas panggilan dari `.env` |
| `fork --mode live` | Hanya dari run live, bukan dari arsip atau contoh |
| `experiment --mode live`, `selfhood --mode live`, dan `--resume` keduanya | `--total-cap-ae` |
| `trial --allow-paid` | `--cap-ae` |

`preflight`, `reconcile` dan `gateway` menghubungi CosmosIn, tetapi tidak meminta jawaban model. `gateway` baru mengirim bila ada engine yang memintanya.

## Mulai

1. Cek pengaturan dan status biaya.

   ```text
   uv run first-commit models
   uv run first-commit check
   ```

2. Jalankan dunia contoh, lalu baca laporannya.

   ```text
   uv run first-commit run --scenario pasar_fajar_ketat
   uv run first-commit report
   ```

3. Untuk mode live, cek key, saldo dan harga dulu. Pemeriksaan ini gratis.

   ```text
   uv run first-commit preflight
   ```

Sakelar live tetap `off` di `.env`. Nyalakan hanya untuk satu perintah dengan `FIRST_COMMIT_LIVE=on` di depannya (Git Bash). Di PowerShell, jalankan `$env:FIRST_COMMIT_LIVE="on"` sebelum perintah dan `Remove-Item Env:FIRST_COMMIT_LIVE` sesudahnya.

## Dunia natural

```text
uv run first-commit run --world natural --fixtures natural_observe_demo
uv run first-commit report
uv run first-commit report --agent a03 --day 3
uv run first-commit natural-checks --to hasil-cek
```

- Setiap akhir hari program menulis `natural_history.json` dan `report.json` di folder run. Bila penulisan gagal, dunia tetap jalan dan pesan kesalahannya muncul di akhir.
- Tagihan yang baru pasti setelah `reconcile` mengubah sisa energi individu mulai pengamatan berikutnya. Perubahannya tercatat sebagai `energy_corrected`, dan hari yang sudah lewat tidak ditulis ulang.
- `terkirim` berarti permintaan sampai ke provider. `diproses` berarti ada bukti model membacanya. Saat provider membatasi laju, pesan tetap di kotak masuk sampai benar-benar dijawab.
- `report` menampilkan satu individu dan satu hari yang diundi dari seed sebelum run dimulai. Mulai audit dari sana supaya tidak memilih cerita yang menarik saja.
- Dunia ini sudah dicoba dengan LLM dalam tiga uji pendek, 264 permintaan dan 20.524 Æ, lalu [satu observasi 30 hari](../experiments/natural-observasi-30-live/hasil.md), 255 permintaan dan 43.662 Æ. Observasi itu tidak memenuhi dua dari tiga syarat kelayakan: jawaban sah 88,2%, dan energi individu habis mulai hari 25.

Sebelum observasi berbayar:

1. Jalankan `estimate --days 30`. Perintah ini menghitung kasus terburuk tanpa mengirim apa pun. Dengan batas bawaan, $0,05 dan 5 panggilan per run, hanya 5 dari 300 kesempatan yang pasti terjangkau.
2. Tetapkan model, batas run dan batas panggilan di `.env`. Setiap individu mendapat bagian yang sama dari batas run.
3. Jalankan `preflight`, lalu `run --world natural --mode live`.

Model, versi prompt, adapter dan tarif dikunci di manifest. Bila salah satunya berubah, dunia itu tidak bisa dilanjutkan secara live. Dunia dari `run` juga berhenti saat siklus biaya 30 hari berganti. Dunia dari `keep` melewati pergantian siklus dan mendapat jatah energi baru. Rekamannya tetap bisa dibaca dan diputar ulang.

### Key di luar folder proyek

Pindahkan isi `.env` ke berkas lain, lalu arahkan program ke sana dengan `FIRST_COMMIT_ENV_FILE=/lokasi/kunci.env`. Backup dan arsip sejarah tidak pernah menyalin berkas ini.

### Gateway sebagai proses terpisah

Gateway memegang key dan ledger. Engine hanya mengirim pertanyaan lewat pipa lokal, tanpa membaca key.

```text
terminal 1: FIRST_COMMIT_LIVE=on uv run first-commit gateway
terminal 2: uv run first-commit run --mode live --via-gateway
```

Jalankan gateway dan engine dari versi program yang sama. Protokolnya sekarang versi 4, dan engine menolak gateway versi lain.

Bila gateway mati, permintaan yang sedang berjalan ditandai `unknown` dan dunia lanjut dengan aturan. Log ada di `private/logs/gateway.log`, paling banyak enam berkas berukuran 1 MB. Isinya ID, hasil dan biaya, tanpa prompt atau jawaban model.

## Berhenti

| Kebutuhan | Perintah |
|---|---|
| Jeda satu dunia | `pause`, lanjutkan dengan `resume` |
| Tutup semua pengiriman berbayar | `stop-paid --reason "alasan"` |
| Buka kembali | `allow-paid`, tambah `--note` bila ada anomali |

`stop-paid` berlaku untuk semua dunia, cabang, uji model dan tugas lain, karena semuanya memakai ledger yang sama. Permintaan yang sudah terkirim tetap diselesaikan dan dicatat. Setelah dibuka kembali, hanya keputusan hari itu yang dikirim. Permintaan lama tidak menumpuk.

Alarm muncul di `billing --live` dan log gateway saat biaya siklus melewati 50%, 80% dan 95% dari batas. Alarm hanya peringatan. Batas siklus, batas run dan spend limit di CosmosIn yang benar-benar menghentikan biaya.

Bila CosmosIn meminta jeda lewat `Retry-After`, program menunggu sampai 60 detik. Jeda yang lebih panjang membuat permintaan berikutnya ditolak sebelum dikirim, tanpa biaya.

## Saldo dan kuota

`billing` menampilkan dua angka yang berbeda:

- **Kas siklus**: plafon dikurangi biaya final dan dana tertahan.
- **Kuota alokasi**: plafon yang belum dijanjikan ke dunia mana pun.

Dunia yang sudah selesai tetap memegang kuotanya sampai siklus berakhir. Karena itu run baru bisa ditolak walau kas masih ada. Contoh: siklus 100.000 Æ dengan dua dunia berkuota 50.000 Æ dan biaya 202 Æ menyisakan kas 99.798 Æ dan kuota 0. Kuota tidak ditarik kembali secara otomatis.

Mempercepat hari simulasi, membuat cabang, mengulang run atau mewariskan energi tidak menambah hak belanja. Siklus dihitung dengan waktu nyata UTC.

## Backup dan pemulihan

```text
uv run first-commit backup --to /lokasi/backup-hari-ini
uv run first-commit restore-backup --from /lokasi/backup-hari-ini
```

- Backup aman dibuat saat dunia sedang berjalan. Penjaga dan backup memakai kunci yang sama, jadi salinan diambil di antara dua giliran. Bila proses lain menulis selama penyalinan, salinan diulang. Setelah lima kali gagal, backup ditolak dengan alasan yang jelas.
- Folder tujuan baru muncul setelah semua berkas selesai diperiksa. Selama belum selesai namanya berakhiran `.sebagian`.
- Backup hanya mencakup folder `runs/` dan ledger biaya. Folder `experiments/`, `trials/`, `routing/`, `akasha/` dan arsip sejarah perlu disalin sendiri.
- Pemulihan memeriksa checksum dan isi database, dan tidak menimpa berkas yang sudah ada.
- Setelah pemulihan, mode live tertutup. Biaya yang terjadi setelah backup dibuat tidak ada di ledger pulihan.
- Backup buatan versi sampai `49832f9` bisa tidak selaras bila dunia berjalan saat disalin. Pemulihannya ditandai `PARSIAL` beserta jumlah keputusan berbayar yang tidak punya jawaban. Keputusan itu tidak dikirim ulang dan akan tercatat `unknown`.
- Jadwal hari berikutnya dihitung dari waktu event di database dunia, jadi ikut pulih. `keeper.json` hanya tampilan.

Langkah membuka live lagi setelah pemulihan:

1. Jalankan `check` untuk melihat apa yang belum jelas.
2. Jalankan `reconcile` untuk mencocokkan biaya yang tertahan dengan CosmosIn.
3. Bila Dashboard CosmosIn membuktikan suatu permintaan tidak ditagih, jalankan `reconcile --decision ID --not-billed "bukti"`.
4. Cocokkan total dengan `billing --live --invoice-usd NOMINAL`. Bila faktur lebih besar, ada biaya yang hilang dari ledger. Tunggu siklus berikutnya atau turunkan spend limit di CosmosIn.
5. Jalankan `allow-paid --note "sudah dicocokkan"`.

Jangan mengganti ledger dengan salinan yang lebih lama hanya karena dunianya dikembalikan ke hari yang lebih awal. Ledger terbaru selalu yang benar.

### Ledger hilang atau tertinggal

Jurnal setiap dunia live di `runs/` mencatat permintaan yang sudah dikirim. Bila salah satunya tidak ada di ledger, ledger dianggap hilang, kosong atau tertinggal:

- tidak ada kiriman baru, juga untuk dunia lain dan siklus baru;
- `check` dan `preflight --keep` menyebut jumlah permintaan yang hilang;
- `backup` ditolak, jadi backup lama yang masih utuh tidak tergeser;
- `restore-backup` tetap memulihkan data, tetapi memberi peringatan.

Jalan keluarnya hanya memulihkan ledger yang sesuai. Tidak ada perintah untuk melewati pemeriksaan ini.

Pemeriksaan ini tidak bisa mendeteksi ledger dan dunia yang sama-sama dikembalikan ke keadaan lama (misalnya snapshot seluruh server), folder dunia yang ikut terhapus, atau biaya di luar dunia `runs/`. Untuk itu pegangannya tetap spend limit API key di CosmosIn.

Setelah program mati mendadak, cukup jalankan `resume`. Permintaan yang statusnya tidak pasti ditahan dan tidak dikirim ulang.

### Kembali ke versi program lama

1. Jalankan `stop-paid`, lalu `backup`.
2. Pindah ke versi lama. Rekaman pasar dari versi mana pun tetap terbaca di versi baru. Versi `69be675` tidak mengenal kolom profil dunia, jadi rekaman yang dibuat setelahnya harus dibaca dengan versi baru. Dunia `natural-4` dan `natural-5` yang dibuat setelah `49832f9` membawa tanda bentuk event di manifest dan juga tidak terbaca oleh versi sebelumnya.
3. Pertahankan `private/billing.sqlite` terbaru dan jalankan `check` sebelum membuka live.

## Eksperimen tanpa merusak dunia asal

```text
uv run first-commit run --scenario pasar_fajar_ketahanan
uv run first-commit fork --run ASAL --day 30 --shock hening:31:30
uv run first-commit fork --run ASAL --day 30 --shock krisis_energi:31:30:80 --stop-below 50
uv run first-commit compare --run ASAL --with CABANG
```

Intervensi hanya bisa berjalan di cabang. Bentuknya `JENIS:HARI:LAMA:PERSEN`, dengan jenis `krisis_energi`, `hening`, `matahari_padam` atau `lupa`. Setiap intervensi mencatat pembuat, hari mulai, lama dan alasan berhenti.

## Kapasitas

Diukur di komputer pengembangan dengan AI contoh, 25 hari simulasi, skenario `pasar_fajar_ketat`.

| Warga | Total Æ | Detik per hari | MB per hari | Warga yang sempat berpikir | Kebutuhan terpenuhi |
|---|---|---|---|---|---|
| 10 | 41.666 | 0,07 | 0,05 | 100% | 98,4% |
| 100 | 41.666 | 0,72 | 0,48 | 0% | 94,0% |
| 1.000 | 41.666 | 7,23 | 4,82 | 0% | 94,0% |
| 100 | 416.660 | 0,54 | 0,46 | 100% | 98,6% |
| 1.000 | 4.166.600 | 7,46 | 4,61 | 100% | 98,5% |

Waktu dan ukuran data naik sebanding dengan jumlah warga. Yang membatasi adalah energi: 41.666 Æ yang dibagi rata ke 100 warga tidak cukup untuk satu keputusan pun. Naikkan populasi live hanya bersama anggarannya.

## Kesiapan live

| Syarat | Status |
|---|---|
| Pembatasan biaya | Teruji dengan uang nyata. Total 171.410 Æ, tidak ada biaya tertahan |
| Penghentian darurat | Teruji dengan server tiruan, termasuk saat permintaan sedang berjalan |
| Rekonsiliasi biaya tertahan | Teruji dengan server tiruan |
| Pemulihan backup | Teruji pada data nyata di folder sementara, tanpa mengirim apa pun |
| Gateway terpisah | Teruji dengan server tiruan |
| Tagihan pada respons error, jawaban terlambat | Teruji dengan server tiruan |
| Dunia natural secara live | Teruji dengan uang nyata, 264 permintaan. Tagihan cocok persis dengan saldo |

Rilis ini belum ditandai siap live secara penuh. Penghentian darurat, rekonsiliasi dan gateway terpisah belum pernah dicoba dengan CosmosIn sungguhan.

## Keterbatasan

- Satu komputer dan satu penulis per dunia. Gateway melayani satu engine pada satu waktu.
- Konsultan, pemerintahan, bahasa warga dan jatah energi harian belum tersedia di mode live.
- Cabang, arsip sejarah, kontak dan pembanding dunia belum tersedia untuk dunia natural. Perintahnya menolak sebelum ada yang berubah.
- Batas siklus hanya mengendalikan pengiriman dari program ini. Nominal faktur ditentukan CosmosIn, jadi pasang juga spend limit di sana.
- Dashboard fase 12 ditunda. Pengamatan masih lewat terminal.
- Ketahanan diuji dengan AI contoh. LLM bisa membuat rencana yang lebih baik atau lebih buruk sebelum energi padam.
- Backup tidak dienkripsi. Simpan di tempat yang hanya bisa dibuka pemilik.
