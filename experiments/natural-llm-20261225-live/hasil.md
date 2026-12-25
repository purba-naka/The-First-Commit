# Hasil uji pertama Natural dengan LLM

Dunia `natural-s42-98a36f64`, 3 hari, 10 individu, `deepseek-v4.1-flash-1214`. [Rancangan](rancangan.md) dikunci sebelum pengiriman.

## Terhadap ambang

| Ukuran | Hasil | Status |
|---|---|---|
| Jawaban sah | 27 dari 30, 90,0% | Lulus tepat di batas |
| Jejak | 30 permintaan, semua terkirim dan tercatat isinya | Lulus |
| Biaya | 1.854 Æ, tidak ada dana tertahan. Saldo provider turun $0,001854, sama persis | Lulus |
| Replay | 233 event identik, juga dari hari 1 | Lulus |

**Ambang 90% menutupi masalah yang sistematis.** Tiga jawaban tidak sah itu adalah seluruh percobaan `set_plan`. Tidak satu pun rencana berhasil dibuat.

| Keputusan | Penyebab |
|---|---|
| a08 hari 1, a09 hari 2 | Langkah ditulis sebagai kata (`"take"`), bukan objek dengan parameter |
| a10 hari 3 | Rencana memuat `leave_mark`, yang tidak diizinkan di dalam rencana |

Prompt `alam-id-1` tidak menjelaskan bentuk satu langkah. Jadi tindakan `set_plan` secara praktis belum tersedia bagi model ini, dan tidak adanya rencana di dunia ini tidak boleh dibaca sebagai pilihan.

## Yang terjadi

| Hal | Jumlah |
|---|---:|
| `take` | 23, empat di antaranya gagal karena bawaan sudah penuh |
| `say` | 3 |
| `leave_mark` | 1 |
| `no_op`, `rest`, `move`, `observe` | 0 |
| Tujuan dibuat | 7, semuanya pada hari 1 |
| Perubahan catatan | 26 dari 27 keputusan sah |
| Penolakan atau filter | 0 dari 30 |

Satu kontak dua arah dapat ditelusuri. a04 mengirim pesan pada hari 2, pesan itu masuk permintaan a07 pada hari 3, dan a07 membalas dengan isi yang merujuk ajakan itu. Balasannya belum sempat dibaca karena uji berakhir.

## Cara membacanya

- Pilihan hampir seragam: 23 dari 27 mengambil barang, dan tujuan yang dibuat berisi gagasan serupa. Semua individu memakai model dan prompt yang sama, jadi keseragaman ini bisa berasal dari model atau prompt.
- Salah satu tujuan menyebut bertahan hidup, padahal dunia ini tidak punya kelaparan atau kematian. Model membawa anggapan dari luar pengamatan.
- Catatan kebanyakan mengulang stok yang memang selalu terlihat. Prompt yang menyebut catatan dan tujuan di format jawaban mungkin ikut mendorongnya.
- Empat pengambilan gagal terjadi walau prompt menyebut batas empat unit.
- Tiga hari, satu seed dan satu model tidak cukup untuk menyimpulkan kecenderungan.

## Usulan berikutnya

Belum dikerjakan, karena rancangan melarang mengubah prompt lalu mengulang dalam sesi yang sama tanpa persetujuan.

1. Buat `alam-id-2` yang menjelaskan bentuk langkah rencana dan lima jenis langkah yang sah, tanpa contoh pilihan.
2. Tampilkan sisa ruang bawaan sebagai angka di pengamatan.
3. Tambahkan ambang per jenis tindakan, supaya kegagalan sistematis tidak tertutup rata-rata.
4. Uji ulang dengan seed lain, termasuk satu run dengan urutan opsi dibalik.

`natural_history.json` hanya berisi ID dan status. Teks tujuan, catatan dan pesan ada di database run yang tidak masuk Git.
