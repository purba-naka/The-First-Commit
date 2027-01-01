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
