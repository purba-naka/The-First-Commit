# Pengamat offline Natural

Membaca hasil satu dunia yang sudah tersimpan, lalu menghitung giliran, rencana, ekologi, komunikasi, individu dan biaya. Alat ini tidak memanggil model, tidak butuh API key, tidak membuka ledger dan tidak mengubah berkas sumber. Hasilnya tidak pernah masuk ke dunia.

Ini bukan evaluasi pilot. Penilaian resmi hanya keluaran `experiments/pilot-3-hari/evaluasi.py` atas hari 1 sampai 72.

## Menjalankan

```bash
uv run --frozen --offline python experiments/natural-pasca-pilot/analisis.py \
  --history experiments/natural-observasi-30-live/dunia/natural_history.json \
  --manifest experiments/natural-observasi-30-live/dunia/manifest.json \
  --from-day 1 --to-day 20 --out runs/analisis-s46-h01-h20
```

Sebut tepat satu sumber. Alat ini tidak pernah memilih run terbaru sendiri.

| Sumber | Isi | Yang tidak bisa dijawab |
|---|---|---|
| `--history` | `natural_history.json` | stok, alasan rencana ditutup, token, panjang teks |
| `--world` | salinan `world.sqlite` | penyelesaian biaya akhir, karena itu ada di ledger |
| `--events` | potongan event JSON: daftar `{day, kind, at, p}` | identitas run, ID event, pemicu, konteks permintaan, token |

| Pilihan | Guna |
|---|---|
| `--manifest` | menambahkan versi aturan dan seed. Ditolak bila milik run lain |
| `--group-day N` | membekukan kelompok pesan pada hari N, lalu melaporkan pesan lintas kelompok sesudahnya |
| `--allow-text` | memindai teks agen untuk token lokasi seperti `l5`. Yang ditulis hanya token, ID dan hari |
| `--compare FOLDER` | menulis `perbandingan.md` terhadap hasil lain dengan jendela hari yang sama |

Taruh hasil di `runs/` karena folder itu diabaikan Git. Folder hasil harus baru.

### Menyiapkan salinan dunia

Ambil `world.sqlite` dari hasil `first-commit backup`, atau dari run yang prosesnya sudah berhenti dan `world.sqlite-wal`-nya 0 byte. Salin berkas itu saja ke folder kosong. Alat menolak berkas yang masih berada di folder run atau punya `-wal`, `-shm` atau `-journal` di sebelahnya. Penolakan ini berdasarkan isi folder, jadi salinan yang diambil saat dunia sedang menulis tetap tanggung jawab yang menyalin.

## Hasil

| Berkas | Isi |
|---|---|
| `manifest.json` | nama, ukuran dan SHA-256 sumber, versi, jendela, hal yang tidak tersedia. Tanpa path lengkap |
| `metrics.json` | agregat, blok 5 hari, blok 24 hari, tindak lanjut pesan, tiap rencana, jaringan pesan, kualitas data |
| `per_agent.csv` | satu baris per individu per blok |
| `candidates.jsonl` | kejadian untuk ditinjau manual |
| `ringkasan.md` | tabel untuk dibaca |

Skema: `analisis-natural-10`. Hasil skema lama tidak bisa dipakai di `--compare`, buat ulang dahulu. Blok mengikuti kalender dunia, jadi blok pertama selalu mulai hari 1. Blok yang hanya tertutup sebagian ditandai `lengkap: false`.

Angka yang tidak terdefinisi ditulis `null` beserta kodenya:

| Kode | Arti |
|---|---|
| `penyebut_kosong` | tidak ada kesempatan yang bisa dihitung |
| `data_hilang` | hari atau baris tidak ada di sumber |
| `tidak_ada_di_sumber` | jenis sumber ini tidak memuatnya |
| `tidak_didukung_versi` | versi aturan itu belum mencatatnya |
| `nilai_belum_diketahui` | biaya belum pasti saat kejadian. Bukan nol |
| `bukti_biaya_hilang` | ada permintaan terkirim tanpa catatan biaya di sumber. Bukan nol |

## Batas waktu

Setiap blok, dan jaringan pada hari pembekuan, dihitung ulang hanya dari data sampai hari akhirnya. Memperpanjang jendela tidak mengubah blok yang sudah lengkap.

- **Tabel per blok:** ketersediaan, masuk konteks dan pesan balik dihitung sampai akhir blok, tertulis di `diamati_sampai_hari`.
- **`tindak_lanjut_pesan`:** pesan yang sama, diamati sampai akhir jendela. Angka ini memang bertambah bila jendela diperpanjang.
- **Jaringan:** hanya pesan dari awal jendela sampai hari pembekuan. Untuk hubungan baru sesudah hari 20, jalankan dari hari 1 dengan `--group-day 20`.
- **Penerima pesan:** event mencatatnya pada hari kirim. Ekspor ringkas baru membuktikannya saat pesan tersedia bagi penerima, jadi angkanya bisa lebih rendah daripada `--world`. Yang belum diketahui dihitung terpisah.
- **Riwayat sebelum jendela** hanya dipakai untuk stok awal, lokasi, rencana yang masih aktif, dan daftar pesan pada kandidat ruang. Daftar itu menyebut rentangnya sendiri.
- **Penyelesaian biaya akhir** di ekspor ringkas adalah nilai saat ekspor dibuat, bukan saat blok berakhir.

## Sumber yang tidak utuh

| Keadaan | Perlakuan |
|---|---|
| ID permintaan, event atau baris ganda | ditolak |
| Individu di luar daftar versi itu, atau ID yang tidak cocok dengan pemilik dan harinya | ditolak |
| Individu hilang pada satu hari | dibaca, ditandai belum lengkap, namanya disebut |
| Permintaan `api` terkirim tanpa catatan biaya | total akhir dan rasio biaya `null`, subtotal dan jumlahnya disebut |
| Penolakan anggaran, blok lokal, belum terkirim, atau contoh sintetis tanpa biaya | bukan bukti yang hilang |
| Versi tidak dapat dibuktikan | ekspor ringkas ditandai belum lengkap, event ditolak. Beri `--manifest` |

## Cara menghitung

- **Kesempatan** adalah giliran yang dibuka. **Dijawab** adalah `ok`, `invalid`, `refused` atau `filtered`. **Sah** dibagi dengan yang dijawab.
- **Sumber tindakan** dihitung terpisah dari hasil permintaan. Pada hari yang sama, jawaban tinjauan bisa tidak sah dan langkah rencana tetap jalan: satu kesempatan, satu tindakan otomatis.
- **Rencana** ditelusuri lewat ID. Pemicu penutupan diambil dari `turns_opened`. Bila event itu tidak ada, pemicunya `null`.
- **Stok** disusun ulang dari pengamatan hari 1, lalu dicocokkan dengan setiap pengamatan, hasil tindakan dan `day_closed`. Selisihnya muncul di `kualitas.ketidaksesuaian_stok`.
- **Ruang yang dibuka individu lain** hanya dicatat bila penempatan itu gagal tanpa pengambilan sebelumnya. Satu pengambilan hanya dipasangkan sekali. Dari `--history` kapasitas tidak bisa diperiksa, jadi kandidatnya ditandai belum terverifikasi.
- **Lokasi dikunjungi** dihitung sejak hari 1 dari lokasi pagi dan tujuan pindah. Lokasi yang hanya terlihat lewat `observe` tidak dihitung.
- **Alat dipakai untuk akibatnya** berarti menyeberang jalur air, melewati jalur kering atau dua lokasi tanpa memakai air, mengambil dua unit, atau mengambil saat bawaan sudah empat.
- **Permintaan dipenuhi** berarti yang diminta memberi barang itu kepada peminta dalam 5 hari sesudahnya. Bisa saja kebetulan.
- **Pemakaian bangunan** menghitung alat yang dibuat di bengkel yang berdiri, dan penyeberangan lewat jembatan tanpa membawa rakit. Manfaat kebun tidak dihitung.
- **Pesan yang disusul pesan balik** berarti penerimanya mengirim pesan ke pengirim dalam 3 hari sesudahnya. Dunia tidak merekam apakah itu memang jawabannya.
- **Kegagalan berulang** berarti tindakan, barang dan sebabnya sama dengan kegagalan individu itu dalam 30 hari sebelumnya. Di dunia lanjutan, kegagalan sebelum hari sambungan tidak terlihat.
- **Berkas pribadi** hanya dihitung jumlah, ukuran dan umurnya. Isinya tidak ditulis.
- **Hari bersama** berarti berada di lokasi yang sama saat pengamatan pagi.
- **Token** mengikuti catatan provider di jurnal. `input_tokens` tidak termasuk `cached_input_tokens`.
- **Pesan balik** adalah pesan ke arah sebaliknya sesudah pesan masuk konteks. Dunia tidak merekam tautan balasan, jadi `balasan_terbukti` selalu `null`.

## Batas

- Satu dunia dan satu seed. Tidak ada kesimpulan sebab-akibat, termasuk saat dua dunia dibandingkan.
- Kandidat adalah kecocokan yang terlihat, bukan motif. Pencocokan teks hanya mengenali token lokasi, bukan makna kalimat.
- Pada `--history`, penerima pesan yang belum sampai di akhir jendela tidak diketahui.
- Aturan selain `natural-1` sampai `natural-19` ditolak bila manifest diberikan, sampai artinya diperiksa.

## Tes

```bash
uv run --frozen --offline python -m pytest -q experiments/natural-pasca-pilot/tests
```

`tests/fixtures/sintetis-history.json` dibuat dari skrip `SCRIPT` di berkas tes dan dicek ulang setiap kali tes berjalan. Isinya sintetis.
