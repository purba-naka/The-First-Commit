# 06A: apakah agent lebih jarang salah hitung bila diberi waktu berpikir?

Rancangan ini ditulis sebelum ada jawaban model, 1 Januari 2027. Rencana induknya [Paket 06](../rancangan/paket-06-mengelola-diri.md).

## Cara

59 situasi asli dari `berbagi-1` (hari 1–97) dan `bersama-1` (hari 98–250) diajukan ulang. Permintaannya disusun ulang dan harus sama persis, menurut SHA-256, dengan yang dulu terkirim. Dunianya tidak berjalan.

| Kelompok | Jumlah | Isi |
|---|---:|---|
| rencana | 25 | dulu membuat rencana yang pasti gagal menurut isi tasnya sendiri |
| gabungan | 14 | dulu mengulang gabungan yang sudah ia ketahui gagal |
| acak | 20 | keputusan lain, sebagai pengaman |

Situasi diundi dengan benih tetap. Setiap situasi dijawab tiga kali dengan tiap cara:

| Cara | Beda |
|---|---|
| `biasa` | tidak ada |
| `coretan` | jawaban diawali kunci `check`, paling banyak 300 karakter |
| `penalaran` | `reasoning_effort` `low`, keluaran paling banyak 4.000 token |

Diputuskan dari tujuh permintaan percobaan, sebelum data utama dikirim: semula `medium`, tetapi dua dari empat jawabannya habis di 4.000 token tanpa sempat menjawab. Tiga percobaan `low` memakai 534 sampai 1.871 token penalaran. Kelompok gabungan berisi 14, bukan 15, karena hanya itu yang tersedia.

Urutan kirim diacak supaya ketiga cara tersebar merata.

## Ukuran

**Utama:** bagian jawaban sah yang tindakannya **pasti gagal**, menurut `first_commit.foresee`, pada 39 situasi kelompok rencana dan gabungan. Pemeriksa itu hanya memakai yang terlihat oleh agent. Pada data lama, 112 dari 117 peringatannya untuk rencana tepat, dan seluruh 170 peringatannya untuk tindakan tunggal tepat.

Lainnya: jawaban sah, ukuran yang sama pada kelompok acak, token, biaya, lama menjawab, dan jenis tindakan.

## Aturan keputusan

- Cara lolos bila ukuran utamanya paling banyak **separuh** dari `biasa`, dan jawaban sahnya **95%** ke atas.
- Bila dua cara lolos, dipakai yang lebih murah.
- Bila tidak ada yang lolos, jawaban tetap seperti sekarang dan bebannya pindah ke pemeriksa rencana.

## Batas

- Situasi dipilih karena dulu salah. Karena itu `biasa` ikut diulang, dan jawaban lama tidak dipakai sebagai pembanding.
- Satu langkah saja. Akibat jangka panjang di dunia tidak terlihat.
- Plafon US$0,45, dihitung dari biaya terburuk sebelum setiap permintaan dikirim.

## Hasil, 1 Januari 2027

531 jawaban, tanpa gangguan penyedia. Biaya seluruhnya 158.714 Æ (US$0,159), termasuk tujuh percobaan awal.

| | `biasa` | `coretan` | `penalaran` |
|---|---:|---:|---:|
| **Utama: tindakan yang pasti gagal** | 58/114 = 50,9% | **18/113 = 15,9%** | 4/109 = 3,7% |
| Kelompok rencana | 31/74 | 12/72 | 0/72 |
| Kelompok gabungan | 27/40 | 6/41 | 4/37 |
| Kelompok acak | 3/60 | 1/60 | 0/59 |
| Jawaban sah | 174/177 = 98,3% | 173/177 = 97,7% | 168/177 = 94,9% |
| Token keluaran, rata-rata | 123 | 251 | 1.547 |
| Lama menjawab, nilai tengah | 1,0 detik | 1,4 detik | 5,2 detik |

Selisih per situasi terhadap `biasa`: `coretan` -35,5 poin (rentang 95% dari bootstrap: -45,3 sampai -25,6), `penalaran` -48,3 poin (-59,8 sampai -36,8).

**Keputusan menurut aturan di atas: `coretan` lolos dan dipakai.** `penalaran` paling tepat, tetapi tidak lolos: jawaban sahnya 94,9%, di bawah 95%, karena sembilan jawaban terpotong di 4.000 token. Selisihnya hanya satu jawaban.

Catatan:

- Biaya per permintaan di uji ini tidak bisa dipakai untuk dunia, karena pertanyaan yang sama diulang sehingga sebagian besar masukannya dari cache. Dari tambahan token keluaran saja, `coretan` menambah sekitar 45 Æ dan `penalaran` sekitar 500 Æ per keputusan, di atas sekitar 216 Æ.
- 61 dari 173 coretan lebih panjang dari 300 karakter, dan tiga jawaban terpotong di 700 token. Batas keluaran perlu dinaikkan sebelum dipakai di dunia.
- `coretan` lebih sering menaruh barang (51 dibanding 32) dan lebih jarang menggabungkan (6 dibanding 24). Yang hilang terutama gabungan yang sudah diketahui gagal, tetapi pengaruhnya pada penjelajahan harus dilihat di dunia.
