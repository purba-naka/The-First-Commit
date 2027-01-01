# Apakah pemeriksa langkah dan sisa ruang teman mengurangi kegagalan yang tersisa?

Ditulis sebelum dunia dijalankan, 2 Januari 2027. Lanjutan dari [uji coretan](../coretan-di-dunia/README.md).

## Yang diubah

Varian `pemeriksa` (`natural-16`) sama dengan `coretan`, ditambah dua hal. Masing-masing menyasar jenis kegagalan yang berbeda, jadi pengaruhnya bisa dibaca terpisah walaupun dijalankan bersama.

| Tambahan | Kegagalan yang disasar | Di tiga dunia coretan |
|---|---|---:|
| Langkah rencana yang pasti gagal tidak langsung dijalankan. Agent ditanya, dan `plan_check` memuat sebabnya | langkah rencana yang gagal | 24 |
| Sisa ruang bawaan teman terlihat di `present` | memberi kepada yang tasnya penuh | 28 |

Pada data lama, peringatan seperti ini untuk langkah yang dijalankan pagi itu tepat 143 dari 143 kali, dan melewatkan 21 kegagalan.

## Dunia

`pemeriksa-1`, `pemeriksa-2` dan `pemeriksa-3` melanjutkan `bersama-1` dari hari 250 sampai hari 280, seed 47. Pembandingnya `coretan-1` sampai `coretan-3`, yang hasilnya sudah diketahui: 10,1%, 6,0% dan 11,8% tindakan gagal.

## Ukuran dan aturan keputusan

Jumlah dari tiga dunia, dibandingkan dengan jumlah tiga pembanding:

- **Langkah rencana yang gagal**, sebelumnya 24 dari 167. Tambahan pertama dipakai bila bagiannya turun paling sedikit separuh.
- **Memberi yang gagal karena penerima penuh**, sebelumnya 28 dari 47 percobaan memberi. Tambahan kedua dipakai bila bagiannya turun paling sedikit separuh.
- **Bagian seluruh tindakan yang gagal**, per dunia, sebagai ukuran umum.

Jawaban sah harus tetap 95% ke atas. Yang dilaporkan sebagai kerugian: keputusan bertambah lebih dari 15%, rencana yang dibuat turun lebih dari separuh, atau pemberian yang berhasil berkurang.

## Batas

- Pembandingnya berjalan pada waktu lain, jadi biaya tidak bisa dibandingkan dengan teliti.
- Tiga dunia per sisi, dengan masa lalu yang sama.
- Plafon US$0,18 untuk tiga dunia.
