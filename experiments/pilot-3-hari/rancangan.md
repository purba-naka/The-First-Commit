# Pilot operasional tiga hari (TERKUNCI)

Disetujui pemilik dan dikunci sebelum permintaan berbayar pertama. Commit yang memuat berkas ini bersama `evaluasi.py` adalah kuncinya. Penguncian ini bukan izin untuk deploy atau mengirim permintaan berbayar. Izin itu diberikan terpisah, pada langkah persiapan terakhir.

## Pertanyaan

Apakah dunia Natural bisa berjalan 72 hari simulasi di VPS, tetap dalam anggaran, dengan catatan biaya utuh, dan pulih dari gangguan operasional? Pilot ini menguji kelayakan operasional. Ia tidak membandingkan varian dan tidak menguji hipotesis tentang perilaku.

Hipotesis: seluruh syarat di bawah terpenuhi. Ambang jawaban sah dan panjang teks belum pernah diuji dengan LLM pada varian `gabungan`, jadi bisa gagal. Pada observasi 30 hari (`natural-3`), teks terlalu panjang mencapai 27 dari 255.

## Yang dikunci

| Hal | Nilai |
|---|---|
| Program | `6d177c906510beac26c06cfaa7066856a5ac08a6` |
| Varian | `gabungan`: `natural-5`, `alam-id-8` |
| Nama, seed, populasi | `pilot`, 47, 10 individu |
| Lama | hari simulasi 1 sampai 72, satu hari per 60 menit |
| Model | `deepseek-v4.1-flash-1214` |
| Tarif per 1 juta token | input $0,065, cache $0,005, output $0,35 (`cosmosin/deepseek-v4.1-flash-1214@2026-12-24`) |
| Batas siklus, dunia, kuota | $4, $2, 7.200 permintaan |
| Spend limit API key di CosmosIn | $2, key khusus VPS |
| Server | Ubuntu 24.04, RAM 8 GB, ledger baru khusus VPS |

Selama pilot, kode, prompt, aturan dan pengaturan tidak diubah, kecuali `STOP_AT` menurut aturan jadwal di bawah. Dunia pilot tidak diteruskan menjadi dunia utama.

Perkiraan biaya $0,11 sampai $0,22, yaitu 560–720 permintaan pada 200–300 Æ. Biaya di atas 30 hari belum pernah diukur.

## Jadwal

`t0` adalah waktu hari 1 dibuka. Hari `n` dibuka sekitar `t0 + (n-1)` jam, jadi hari 72 sekitar `t0 + 71` jam. Hari yang terlewat tidak dikejar.

- `t0` tidak boleh antara 03:20 dan 04:00 UTC, supaya tiga backup terjadwal (03:20–03:30 UTC) jatuh di dalam pilot.
- `FIRST_COMMIT_STOP_AT` diisi `t0 + 71 jam 30 menit`.
- `STOP_AT` hanya boleh diperpanjang karena **gangguan operasional yang terdokumentasi**: server atau layanan mati, jaringan atau provider tidak bisa dihubungi, latihan gangguan di bawah, atau pemeriksaan operator atas anomali. Perpanjangannya sebesar pergeseran yang ditimbulkan, hanya untuk mencapai hari 72.
- Menunggu jatah harian atau kuota, energi individu habis, dan jawaban tidak sah **bukan** alasan perpanjangan.
- Catatan tiap perpanjangan ditulis sebelum `STOP_AT` diubah: waktu, penyebab, potongan `journalctl` sebagai bukti, lama pergeseran, serta `STOP_AT` lama dan baru. Pergeseran tanpa catatan tidak diperpanjang.
- Batas terakhir `t0 + 96 jam`, apa pun sebabnya. Bila hari 72 belum ditutup saat itu, layanan dimatikan dan syarat 72 hari gagal.
- Bila hari 73 sempat dibuka, biayanya dilaporkan tetapi harinya tidak dinilai.

## Syarat lulus

Semua dihitung atas **seluruh hari 1–72 sekaligus**. Tidak ada hari atau blok yang dikeluarkan atau dibaca terpisah. Statistik per 24 hari hanya keterangan dan tidak menentukan lulus atau gagal.

**Ambang, penyebut dan `evaluasi.py` tidak diubah sesudah pilot dimulai.** Penilaian memakai `evaluasi.py` dari commit penguncian. Bila ditemukan kesalahan hitung, keluaran aslinya tetap dilaporkan, dan koreksinya ditulis terpisah beserta alasannya.

"Kesempatan" adalah giliran keputusan yang benar-benar dibuka. Individu yang tidur atau menjalankan rencana tidak membuka giliran, jadi jumlahnya bisa di bawah 720. "Dijawab" adalah hasil `ok`, `invalid`, `refused` atau `filtered`.

| Syarat | Penyebut | Ambang |
|---|---|---|
| Hari 1–72 ditutup berurutan | 72 | 72 |
| Jawaban sah | dijawab | minimal 90% |
| Tertunda anggaran atau kuota (`budget_denied`, semua alasan) | kesempatan | maksimal 5% |
| Gagal karena teks terlalu panjang | dijawab | maksimal 2% |
| Kesempatan tanpa jawaban dan bukan tertunda | kesempatan | maksimal 5% |
| Audit ledger, kelengkapan terhadap jurnal dunia | | bersih |
| Permintaan ganda, biaya belum jelas | | nol |
| Biaya tiap permintaan di dunia sama dengan ledger | | semua |
| Replay dari awal | | identik |
| Semua latihan gangguan | | lulus |

Ambang jawaban sah, tertunda dan teks panjang berasal dari usulan auditor. Ambang tanpa jawaban 5% ditambahkan dan disetujui pemilik sebelum pilot.

Pilot lulus hanya bila semua baris lulus. Hasil gagal dilaporkan apa adanya, dan ambang tidak diubah sesudah melihat data.

## Latihan gangguan

Nomor hari adalah perkiraan waktu pelaksanaan. Kecuali nomor 2, lakukan sesudah satu hari ditutup dan selesaikan sebelum hari berikutnya dibuka.

| No | Sekitar hari | Tindakan | Lulus bila |
|---:|---:|---|---|
| 1 | 3 | `sudo systemctl restart first-commit` | jadwal tidak maju lebih cepat, tidak ada kiriman tambahan |
| 2 | 10 | `sudo systemctl kill -s SIGKILL first-commit` segera sesudah hari dibuka | layanan hidup lagi, hari dilanjutkan, tidak ada permintaan ganda |
| 3 | 20 | `sudo tfc backup --to /var/backups/first-commit/latihan-d20`, lalu pulihkan ke `/var/tmp/uji-pulih` | restore tanpa `PARSIAL` atau peringatan, replay salinan identik |
| 4 | 20 | di salinan itu saja: hapus ledger salinan, jalankan `check` dan `backup` | `check` menyebut ledger hilang, `backup` ditolak |
| 5 | 30 | `sudo reboot` | layanan hidup sendiri, dunia lanjut |
| 6 | 40 | `sudo tfc stop-paid --reason latihan`, lalu `sudo tfc allow-paid --note latihan` | selama tertutup tidak ada kiriman, lalu lanjut |
| 7 | 50 | `sudo tfc pause --run pilot`, lalu `resume` | tidak ada kiriman selama jeda |
| 8 | tiap malam | backup terjadwal | tiga backup terbentuk dan lolos pemeriksaan restore |

Latihan 3, 4 dan 8 dikerjakan di folder lain tanpa berkas pengaturan, sehingga tidak ada API key dan tidak bisa mengirim apa pun:

```bash
sudo install -d -m 0700 -o firstcommit -g firstcommit /var/tmp/uji-pulih
cd /var/tmp/uji-pulih
sudo -u firstcommit /opt/first-commit/.venv/bin/first-commit restore-backup --from /var/backups/first-commit/latihan-d20
sudo -u firstcommit /opt/first-commit/.venv/bin/first-commit check
sudo -u firstcommit /opt/first-commit/.venv/bin/first-commit replay --run pilot
```

`check` pada salinan yang utuh tetap menyatakan belum siap karena ledger hasil pemulihan ditandai `restored`. Itu perilaku yang diharapkan.

## Kapan dihentikan

Matikan layanan dan jangan lanjutkan bila:

- ada `ledger hilang atau tertinggal` di luar latihan 4;
- audit ledger tidak bersih, atau total biaya tidak cocok dengan dashboard CosmosIn;
- ada biaya belum jelas yang tidak bisa diselesaikan `reconcile`;
- provider meminta berhenti, atau versi model atau tarif berubah;
- sesudah hari 5, jawaban sah kumulatif di bawah 80%;
- biaya nyata melewati $0,50.

Penolakan atau filter provider menutup keputusan itu saja, tidak dikirim ulang dan tidak dialihkan. Jawaban tidak sah dan energi habis tidak diperbaiki selama pilot. Keduanya dicatat sebagai hasil.

Pilot yang dihentikan tetap dievaluasi atas 72 hari, dan hari yang tidak berjalan membuat syarat pertama gagal.

## Persiapan, sebelum permintaan pertama

1. Pasang menurut `deploy/VPS.md`. Gladi layanan tanpa biaya dengan override di bawah, tetapi `--mode fixture --name latihan`, untuk latihan 1–5 dan 7. Latihan 6 hanya berlaku pada ledger live, jadi tidak digladikan. Folder dunia latihan dihapus sebelum lanjut.
2. Ganti nama dunia layanan dengan `sudo systemctl edit first-commit`:

   ```ini
   [Service]
   ExecStart=
   ExecStart=/opt/first-commit/.venv/bin/first-commit keep --mode live --name pilot
   ```

3. Isi `/etc/first-commit/env` sesuai tabel di atas. API key diisi pemilik langsung di server.
4. `sudo tfc preflight --keep --name pilot` harus berkode 0.
5. Pemilik memberi izin eksplisit, baru `sudo systemctl enable --now first-commit`.

## Evaluasi

Sesudah hari 72 ditutup, matikan layanan, buat backup, lalu:

```bash
cd /var/lib/first-commit
sudo -u firstcommit /opt/first-commit/.venv/bin/python /opt/first-commit/experiments/pilot-3-hari/evaluasi.py \
  runs/pilot private/billing.sqlite
sudo tfc billing --live --invoice-usd NOMINAL_DARI_DASHBOARD
```

`evaluasi.py` hanya membaca. Ia membaca seluruh event hari 1–72. Ringkasan `report` tidak dipakai untuk menilai karena hanya memuat 30 hari terakhir.

## Yang dilaporkan

Ditentukan sekarang supaya tidak memilih cerita sesudahnya:

1. Keluaran `evaluasi.py` utuh, lulus maupun gagal.
2. Catatan setiap latihan gangguan dan setiap pergeseran `STOP_AT`.
3. Total biaya dan selisih dengan dashboard.
4. Statistik per 24 hari (hari 1–24, 25–48, 49–72) dari `evaluasi.py`: kesempatan, hasil, biaya, alasan tidak sah, perubahan tujuan dan catatan, serta jenis tindakan seluruh dunia dan per individu dengan penyebutnya. Deskriptif saja, tanpa kesimpulan tentang kecenderungan.

## Verifikasi sebelum penguncian

| Pemeriksaan | Hasil |
|---|---|
| `test_guard.py` asli auditor, SHA-256 `13da2bda6f166cdab23c305ddd99698f15cc515f5399c4b23ef499acd5b0a37d` | 5/5 lulus pada program di atas, 4/5 gagal pada `6ffa9fe` |
| Regresi lengkap | 894 lulus di Windows, 894 di Ubuntu 24.04 |
| `evaluasi.py` pada observasi 30 hari | jawaban sah, tertunda dan biaya sama dengan laporan yang sudah diaudit |
| `evaluasi.py` pada dunia fixture 72 hari | seluruh 72 hari dinilai |

Belum ada yang diuji di VPS sungguhan atau dengan LLM pada program ini.

## Batas penafsiran

Satu dunia, satu model, satu seed. Lulus berarti operasionalnya layak untuk 72 hari, bukan untuk berbulan-bulan, dan tidak menguji pergantian siklus 30 hari. Pemeriksaan ledger tidak mendeteksi ledger dan dunia yang dikembalikan bersamaan ke keadaan lama.
