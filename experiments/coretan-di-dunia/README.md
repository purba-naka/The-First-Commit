# Apakah coretan membuat agent lebih jarang gagal di dunia?

Ditulis sebelum dunia dijalankan, 1 Januari 2027. Dasarnya [06A](../penalaran-06a/README.md): pada satu langkah, coretan menurunkan tindakan yang pasti gagal dari 51% menjadi 16%. Uji ini melihat apakah hal yang sama terjadi selama 30 hari.

## Dunia

Semua melanjutkan `bersama-1` dari hari 250 sampai hari 280, seed 47, model `deepseek-v4.1-flash-1214`. Bedanya hanya coretan.

| | Aturan | Dunia |
|---|---|---|
| Pembanding | `natural-14`, varian `merapikan` | `merapikan-uji-1`, `banding-1`, `banding-2` |
| Perlakuan | `natural-15`, varian `coretan` | `coretan-1`, `coretan-2`, `coretan-3` |

`merapikan-uji-1` sudah selesai sebelum rancangan ini ditulis dan hasilnya sudah diketahui: 60 dari 299 tindakan gagal (20%). Lima dunia lain berjalan di VPS, bergantian satu hari demi satu hari, supaya waktu kirimnya merata.

## Ukuran

**Utama:** bagian tindakan yang gagal, hari 251–280, termasuk langkah rencana.

Lainnya:
- kegagalan yang sudah pasti menurut `first_commit.foresee`, per keputusan
- rencana yang selesai
- kegagalan dengan sebab dan barang yang sama dalam 30 hari
- penjelajahan: gabungan baru yang dicoba, lokasi yang didatangi
- bahan dipasang, pemberian, pesan
- pemakaian dan isi berkas pribadi
- jawaban sah, token dan biaya

## Aturan keputusan

- **Coretan dipakai** bila bagian gagal di ketiga dunia coretan lebih rendah daripada di ketiga pembanding, dan jawaban sahnya 95% ke atas. Bila coretan tidak berpengaruh, susunan seperti itu muncul kebetulan 1 dari 20 kali.
- Bila rata-ratanya lebih rendah tetapi dunianya saling tumpang tindih, hasilnya **belum jelas**.
- Bila gabungan baru yang dicoba turun lebih dari separuh, itu dilaporkan sebagai kerugian, apa pun hasil utamanya.

## Batas

- Tiga dunia per sisi hanya bisa menunjukkan perbedaan besar.
- Semua dunia punya masa lalu yang sama, jadi hasilnya tentang kelompok agent ini.
- Plafon US$0,40 untuk lima dunia baru. Penjalannya berhenti sebelum satu hari berikutnya bisa melewatinya.

## Hasil, 1 Januari 2027

Lima dunia selesai di VPS pukul 22.34 WIB tanpa dimulai ulang. Biayanya 188.443 Æ (US$0,188). Replay keenam dunia identik, dan biaya lima dunia baru sama dengan ledgernya.

| | `merapikan-uji-1` | `banding-1` | `banding-2` | `coretan-1` | `coretan-2` | `coretan-3` |
|---|---:|---:|---:|---:|---:|---:|
| **Utama: tindakan gagal** | 20,1% | 16,4% | 16,6% | **10,1%** | **6,0%** | **11,8%** |
| Keputusan yang sudah pasti gagal | 15,7% | 14,8% | 11,7% | 7,3% | 1,9% | 4,8% |
| Jawaban sah | 100% | 96,2% | 98,6% | 99,2% | 99,2% | 98,8% |
| Kegagalan berulang dalam 30 hari | 21 | 12 | 22 | 5 | 4 | 9 |
| Rencana selesai / gagal | 4 / 10 | 3 / 10 | 4 / 9 | 8 / 12 | 8 / 5 | 11 / 7 |
| Gabungan baru yang dicoba | 2 | 2 | 1 | 4 | 3 | 4 |
| Permintaan barang, dipenuhi | 0 | 0 | 0 | 9, 1 | 10, 3 | 9, 1 |
| Pemberian berhasil | 2 | 2 | 7 | 2 | 3 | 12 |
| Pesan | 1 | 4 | 2 | 16 | 8 | 2 |
| Æ per keputusan | 182 | 123 | 118 | 180 | 152 | 152 |

**Keputusan menurut aturan di atas: coretan dipakai.** Ketiga dunia coretan lebih rendah daripada ketiga pembanding, dan semua jawaban sahnya di atas 95%. Gabungan baru tidak turun.

Catatan:

- Rata-rata bagian gagal turun dari 17,7% menjadi 9,3%.
- Permintaan barang, yang tidak pernah terjadi di ketiga pembanding, muncul di ketiga dunia coretan. Ini tidak diduga sebelumnya, jadi baru petunjuk, belum kesimpulan.
- `merapikan-uji-1` lebih mahal karena berjalan sendirian di waktu lain, sehingga lebih sedikit masukannya dari cache. Dibandingkan `banding-1` dan `banding-2` yang berjalan bersamaan, coretan menambah biaya sekitar 34% per keputusan.
- `AKU.md` lebih sedikit dipakai di dunia coretan. Sebagian besar tulisannya masuk ke berkas topik.
- a06 tetap mencari bangunan yang belum jadi, sekarang dengan bertanya kepada agent lain.
