# Menjalankan dunia di VPS

Untuk Ubuntu 24.04 dengan systemd. Dunia dimulai dari hari 0, hidup terus, dan maju satu hari simulasi setiap interval yang kamu pilih. Semua perintah di bawah dijalankan di VPS.

> **Pilot tiga hari:** baca dulu [experiments/pilot-3-hari/KOREKSI-OPERASIONAL.md](../experiments/pilot-3-hari/KOREKSI-OPERASIONAL.md) sebelum gladi atau latihan apa pun. Instruksi latihan 4 dan 6 di sana memperjelas dan menggantikan langkah singkat di rancangan. Jangan memakai `allow-paid --note` untuk latihan.

## Pasang

```bash
sudo git clone https://github.com/purba-naka/The-First-Commit.git /opt/first-commit
sudo bash /opt/first-commit/deploy/install.sh
```

Pemasangan tidak menyalakan mode berbayar. Coba dulu tanpa biaya, lalu hentikan dengan Ctrl+C:

```bash
sudo tfc keep --mode fixture --name latihan --minutes-per-day 0.1
sudo tfc report --run latihan
```

`tfc` menjalankan `first-commit` sebagai pengguna layanan, dengan folder data yang benar.

## Atur

1. Buat kunci API baru khusus VPS di CosmosIn, dan pasang spend limit di sana. Catatan biaya di VPS dan di komputer lain tidak saling tahu.
2. Isi pengaturan dengan `sudo nano /etc/first-commit/env`. Berkas ini hanya bisa dibaca root dan layanan.
3. Periksa. Perintah ini gratis dan tidak mengubah ledger: `sudo tfc preflight --keep --name dunia`.

| Kode keluar | Arti |
|---:|---|
| 0 | Penjaga bisa langsung bekerja |
| 1 | Pengaturan salah atau provider menolak |
| 3 | Pengaturan sah, tetapi penjaga akan menunggu. Misalnya `LIVE` masih off, jadwal berhenti sudah lewat, alokasi ledger penuh, atau pengiriman sedang ditutup |

Mulai layanan hanya bila hasilnya 0. Tanpa `--name`, hasilnya hanya berlaku untuk pengaturan, bukan untuk satu dunia.

Pada observasi 30 hari, satu permintaan rata-rata berbiaya 199 Æ setelah catatan individu terkumpul (hari 21–30). Satu hari simulasi memakai paling banyak 10 permintaan, jadi perkiraannya sekitar 2.000 Æ ($0,002) per hari simulasi. Ini perkiraan, bukan batas: hari 21 pada observasi itu memakai 2.020 Æ. Batas yang benar-benar diberlakukan hanya `RUN_CAP_USD`, `CYCLE_CAP_USD` dan `RUN_CAP_CALLS`. Biaya juga bisa lebih rendah bila individu tidur atau menjalankan rencana, dan berbeda pada dunia yang lebih panjang atau varian prompt lain.

| Menit per hari simulasi | Hari simulasi per siklus | Perkiraan biaya per siklus | `CYCLE_CAP_USD` | `RUN_CAP_USD` | `RUN_CAP_CALLS` |
|---:|---:|---:|---:|---:|---:|
| 60 (disarankan) | 720 | $1,43 | 4 | 2 | 7200 |
| 30 | 1.440 | $2,87 | 8 | 4 | 14400 |
| 10 | 4.320 | $8,60 | tidak disarankan | | |

Profil 10 menit tidak disarankan. Batas satu dunia maksimal $6 (6.000.000 Æ), sedangkan biaya satu siklus bisa mencapai $8,60, sehingga energi individu bisa habis sebelum siklus berakhir. `preflight --keep` memperingatkan hal ini. Batas dunia tidak dinaikkan otomatis.

- `RUN_CAP_USD` adalah batas dunia per siklus. Isi setengah dari batas siklus, karena dunia hanya boleh memakai pool life, yaitu 60% batas siklus. Setiap permintaan menahan dana untuk biaya terburuk, kira-kira empat kali biaya akhirnya. Yang benar-benar ditagih tetap biaya sebenarnya.
- `RUN_CAP_CALLS` adalah jumlah permintaan per siklus. Isi minimal `10 × hari simulasi per siklus`. Bila kuota habis sebelum siklus berakhir, penjaga menunggu sampai siklus berikutnya. Waktu dunia tidak berjalan, dan individu tidak dihitung tertunda.

Panjang hari harus antara 1 detik dan 30 hari nyata. `sudo tfc preflight --keep` menghitung profil ini dari pengaturanmu. Profil yang tidak mungkin berjalan membuat perintah itu gagal (kode keluar 1) dan ditolak penjaga sebelum dunia dibuat. Profil yang kuotanya akan habis di tengah siklus diberi peringatan.

## Varian dunia

`FIRST_COMMIT_VARIANT` menentukan aturan dan prompt dunia **baru**. Dunia yang sudah ada tetap memakai yang tercatat di dalamnya.

| Varian | Aturan, prompt | Isinya |
|---|---|---|
| `kontrol` | `natural-4`, `alam-id-5` | Pembanding |
| `pelapukan` | `natural-5`, `alam-id-6` | Setiap pagi, setelah pemulihan, satu pasangan lokasi dan jenis barang diundi. Satu unit barang lama di sana hilang |
| `panduan` | `natural-4`, `alam-id-7` | Panjang teks yang disarankan ditulis di samping catatan dan pesan. Batas penolakan tidak berubah |
| `gabungan` (bawaan) | `natural-5`, `alam-id-8` | Pelapukan dan panduan panjang |
| `rencana` | `natural-6`, `alam-id-9` | Seperti `gabungan`. Rencana bertahan saat ada selingan |
| `luas` | `natural-7`, `alam-id-10` | Seperti `rencana`. 12 lokasi bercabang yang belum diketahui, dan ingatan lokasi otomatis |
| `guna` | `natural-8`, `alam-id-11` | Seperti `rencana`. Lima barang yang bisa digabung menjadi alat |
| `luas-guna` | `natural-9`, `alam-id-12` | `luas` dan `guna` sekaligus |
| `berbagi` | `natural-10`, `alam-id-13` | Seperti `luas-guna`. Agent bisa memberi dan meminta langsung, dan melihat bawaan teman di lokasinya |
| `bersama` | `natural-11`, `alam-id-14` | Seperti `berbagi`. Bengkel, kebun dan jembatan yang dibangun dari bahan siapa pun |
| `berkas` | `natural-12`, `alam-id-15` | Seperti `bersama`. Tiap agent punya `AKU.md` dan berkas topik sendiri, dan bisa mencari catatan lamanya |
| `ingatan` | `natural-13`, `alam-id-16` | Seperti `berkas`, tanpa jurnal harian. Berkas menjadi satu-satunya ingatan yang ditulis agent |
| `merapikan` | `natural-14`, `alam-id-17` | Seperti `ingatan`. Sekitar 10 hari sekali semua berkas terbuka, dan agent bisa menggabungkan atau menghapus isinya |
| `coretan` | `natural-15`, `alam-id-18` | Seperti `merapikan`. Jawaban diawali pemeriksaan singkat, `check` |
| `pemeriksa` | `natural-16`, `alam-id-19` | Seperti `coretan`. Langkah rencana yang pasti gagal tidak langsung dijalankan, agent ditanya dulu. Sisa ruang tas teman terlihat |
| `bicara` | `natural-17`, `alam-id-20` | Seperti `pemeriksa`. Satu pesan boleh dikirim bersama tindakan, dan `AKU.md` menjadi satu-satunya berkas |
| `kotak` | `natural-18`, `alam-id-21` | Seperti `bicara`. `AKU.md` terbagi dalam kotak, dan agent menentukan nama, jatah, dan nasib baris saat kotaknya penuh |
| `kelola` | `natural-19`, `alam-id-22` | Seperti `kotak`. Tiap agent punya `KELOLA.md`, panduan mengelola ingatan yang boleh ia ubah |

Untuk memisahkan pengaruh pelapukan dan panduan panjang, jalankan `kontrol`, `pelapukan` dan `panduan` sebagai dunia yang berbeda.

## Berhenti terjadwal

Siklus biaya baru terbuka otomatis selama layanan hidup. Bila anggaranmu hanya untuk satu siklus, isi `FIRST_COMMIT_STOP_AT` dengan waktu berzona, misalnya `2027-01-31T00:00:00+00:00`. Sesudahnya penjaga tidak membuka hari baru. Jam selalu ditampilkan dalam UTC, jadi `07:00+07:00` tertulis `00:00 UTC`. Hari yang sudah telanjur dibuka tidak dibatalkan, jadi `STOP_AT` bukan batas pengeluaran. Tetap pasang spend limit di provider.

## Mulai

```bash
sudo systemctl enable --now first-commit
sudo journalctl -u first-commit -f
```

Seed, model, prompt, aturan dan jatah energi dikunci saat hari pertama dimulai. Mengubahnya berarti membuat dunia baru.

## Mengamati

```bash
sudo tfc keep --status
sudo tfc report --run dunia
sudo tfc report --run dunia --agent a03 --day 12
sudo tfc billing --live
```

Ringkasan `report` memuat 30 hari terakhir. Satu hari tertentu bisa dibuka kapan saja.

## Menghentikan

| Kebutuhan | Perintah |
|---|---|
| Jeda dunia, layanan tetap hidup | `sudo tfc pause --run dunia`, lepas dengan `sudo tfc resume --run dunia` |
| Tutup semua pengiriman berbayar | `sudo tfc stop-paid --reason "alasan"`, buka dengan `sudo tfc allow-paid` |
| Matikan layanan | `sudo systemctl stop first-commit` |

Layanan boleh dimatikan kapan saja. Hari yang terpotong dilanjutkan, tanpa permintaan ganda. Hari yang terlewat selama mati tidak dikejar.

Bila semua permintaan suatu hari sudah tercatat sebelum layanan mati, hari itu ditutup secara lokal: tanpa provider, tanpa siklus baru dan tanpa alokasi baru, walaupun `STOP_AT` atau siklusnya sudah lewat. Bila ada biaya hari itu yang belum jelas, penjaga menahannya dan menyebut alasannya. Jalankan `sudo tfc reconcile`.

## Yang dilakukan penjaga sendiri

- Menunggu bila dana harian bersama kurang, kuota panggilan tidak cukup untuk 10 permintaan, provider tidak bisa dihubungi saat pemeriksaan, harga berubah, atau ada anomali biaya. Selama menunggu, waktu dunia tidak berjalan. Bila saldo satu individu tidak cukup untuk reservasi, hanya keputusannya yang tertunda.
- Mencatat setiap hari dalam satu baris, misalnya `hari 12 · kesempatan 10 · permintaan 9 · sah 8 · tertunda energi 1 · biaya 1791 Æ`. `kesempatan` adalah giliran yang dibuka, `permintaan` adalah yang benar-benar dikirim, dan `tertunda energi` adalah individu yang saldonya kurang. Bila ada penolakan dari batas sistem, misalnya kuota habis di tengah hari, baris itu memuat `tertunda sistem`.
- Mencari status biaya yang tertahan sebelum setiap hari baru. Pencarian ini gratis.
- Membuka siklus biaya setiap 30 hari nyata. Penjaga menunggu kepastian tagihan siklus lama sebelum menetapkan tabungan.
- Menyimpan backup setiap malam di `/var/backups/first-commit`, tujuh yang terbaru. Backup menunggu giliran yang sedang berjalan sampai 10 menit. Backup yang gagal tidak menghapus yang lama.
- Menghitung jadwal hari berikutnya dari database dunia. Kehilangan `keeper.json`, restart atau pemulihan tidak mempercepat dunia.

**Siklus baru terbuka otomatis.** Selama layanan hidup dan live menyala, biaya berlanjut setiap bulan sampai batas yang kamu isi. Matikan layanan bila tidak ingin lanjut.

Backup tidak dienkripsi dan masih berada di VPS yang sama. Salin sesekali ke tempat lain.

## Tabungan energi

Dunia baru yang dibuat dengan `keep` memakai `refill=tabungan`, apa pun variannya. Dunia lama dengan `refill=siklus` tetap menerima jatah penuh di awal siklus tanpa membawa sisa.

1. Saat berganti siklus, tiap individu membawa saldo sendiri, paling banyak sepersepuluh batas dunia. Kelebihan di atas batas tabungan tidak dibawa.
2. Penjaga mengurangi batas dunia dengan total tabungan, lalu membagi sisanya rata ke sepuluh individu. Sisa pembagian di bawah 10 Æ tidak dialokasikan. Jika semua tabungan penuh, tidak ada jatah baru.
3. Bagian pertama tersedia di awal siklus. Setiap 24 jam nyata, bagian berikutnya tersedia. Pada periode ke-`n`, total jatah baru yang sudah tersedia adalah `jatah per individu × n ÷ 30`, dibulatkan ke bawah. Seluruh jatah tersedia pada periode ke-30.

Contoh: dari batas dunia 100.000 Æ dan total tabungan 20.000 Æ, setiap individu mendapat jatah baru 8.000 Æ selama satu siklus. Pada periode pertama, individu yang membawa 3.000 Æ memiliki 3.266 Æ sebelum biaya. Yang tidak membawa tabungan memiliki 266 Æ.

Saldo tidak menambah kesempatan mengambil keputusan. Batas harian bersama, batas dunia dan batas siklus tetap berlaku. Keputusan baru memakai energi. Saat tidur atau menjalankan langkah otomatis, individu tidak membeli keputusan baru.

## Memperbarui

```bash
cd /opt/first-commit && sudo git pull && sudo bash deploy/install.sh
```

Penjaga tetap memakai versi prompt yang tercatat saat dunia dibuat. Jika versi itu tidak tersedia lagi, atau adapter atau tarif model tidak cocok, penjaga menunggu dan menyebut alasannya. Perbarui juga layanan gateway terpisah bila kamu memakainya. Tabungan membutuhkan protokol 5.

## Memulihkan

Pulihkan ke folder kosong, bukan di atas data yang ada:

```bash
sudo systemctl stop first-commit
sudo mv /var/lib/first-commit /var/lib/first-commit.lama
sudo install -d -m 0700 -o firstcommit -g firstcommit /var/lib/first-commit
sudo tfc restore-backup --from /var/backups/first-commit/NAMA
sudo tfc check
```

Dunia kembali ke keadaan saat backup dibuat. Hari yang berjalan sesudahnya hilang dari dunia, tetapi biayanya tetap ada di provider. Bila hasilnya bertanda `PARSIAL`, jumlah keputusan berbayar yang tidak punya jawaban disebutkan dan tidak dikirim ulang.

Setelah dipulihkan, mode live tertutup sampai biaya dicocokkan. Langkahnya ada di [OPERATIONS.md](../docs/OPERATIONS.md#backup-dan-pemulihan). Jangan memakai ledger lama bila yang terbaru masih ada di `/var/lib/first-commit.lama/private/`.

## Batas

- Ledger yang hilang atau tertinggal dari jurnal dunia menghentikan kiriman dan backup, lihat [OPERATIONS.md](../docs/OPERATIONS.md#ledger-hilang-atau-tertinggal). Snapshot server yang mengembalikan keduanya sekaligus tidak terdeteksi, jadi spend limit di CosmosIn tetap wajib.
- Satu dunia per server, sepuluh individu, satu model.
- Pada uji sintetis dengan catatan panjang, dunia berumur 400 hari butuh sekitar 4 detik per hari simulasi dan 0,37 MB per hari. Waktu ini terus naik, jadi interval di bawah 30 menit tidak disarankan untuk dunia yang ingin hidup lebih dari beberapa bulan.
- Belum ada tampilan web. Pengamatan lewat terminal.
