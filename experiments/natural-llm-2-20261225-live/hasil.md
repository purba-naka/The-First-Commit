# Hasil uji kedua Natural dengan LLM

Tiga dunia, masing-masing 10 individu dan 5 hari, `deepseek-v4.1-flash-1214`, prompt `alam-id-2`. [Rancangan](rancangan.md) dikunci di `971c36b` sebelum pengiriman.

**Uji ini tidak lulus.** Dua dari lima ambang gagal.

| Ukuran | Hasil | Status |
|---|---|---|
| Jawaban sah, digabung | 129 dari 142, 90,8% | Lulus |
| `set_plan` sah | 8 dari 12, 66,7% | **Gagal**, ambang 80% |
| Jenis lain dengan minimal 5 percobaan | `take` 55/56, `observe` 9/10, `say` 23/26, `drop` 25/29 | Lulus, terendah 86,2% |
| `take` gagal karena bawaan penuh | 4 dari 61, 6,6% | **Gagal**, ambang 5%. Uji pertama 17,4% |
| Biaya dan replay | 9.151 Æ, sama persis dengan penurunan saldo $0,009151. Tiga replay identik | Lulus |

`move` (4), `no_op` (4) dan `leave_mark` (1) dicoba kurang dari 5 kali. Tidak ada `rest` atau `cancel_plan` di ketiga dunia. Tidak ada penolakan atau filter.

## Penyebab jawaban tidak sah

Bentuk rencana sudah beres: langkah pada seluruh 12 percobaan `set_plan` sah. Pada uji pertama, 0 dari 3.

Semua 13 jawaban tidak sah punya satu penyebab yang sama, yaitu teks melebihi 160 karakter. Dua belas terjadi di catatan pribadi dan satu di pesan. Panjang catatannya 161 sampai 235 karakter, padahal batasnya tertulis di prompt. Keputusan yang memuat rencana cenderung disertai catatan panjang, sehingga `set_plan` paling terkena.

Batas 160 karakter untuk pesan dan tanda berasal dari panduan proyek. Batas yang sama untuk tujuan dan catatan adalah pilihan implementasi, dan pilihan itu ternyata membuang keputusan yang isinya sah.

## Yang terjadi di tiap dunia

| | A, seed 43 | B, seed 44 | C, seed 43 terbalik |
|---|---:|---:|---:|
| Kesempatan | 50 | 49 | 43 |
| Keputusan sah | 47 | 43 | 39 |
| `set_plan` dicoba | 0 | 3 | 9 |
| Langkah rencana dijalankan | 0 | 1 | 8 |
| Perpindahan yang berhasil | 0 | 1 | 5 |
| Pesan | 2 | 12 | 9 |
| `drop` gagal atau kalah karena lokasi penuh | 13 dari 16 | 5 dari 7 | 2 dari 2 |

- **Kebuntuan.** Setelah bawaan penuh, banyak individu mencoba menaruh barang di lokasi yang juga penuh, dan sebagian mengulanginya. Pindah lokasi selalu mungkin, tetapi di dunia A tidak ada yang berhasil atau mencoba pindah.
- **Percakapan.** Beberapa pasangan saling membalas selama beberapa hari. Isinya hampir selalu bertukar info stok dan mengajak berkoordinasi. Belum ada tukar barang yang terjadi.
- **Tujuan.** Sebagian besar dibuat pada hari 1 dengan isi serupa: mengumpulkan barang lalu menjelajah. Satu individu di dunia C menyelesaikan tujuannya, membuat tujuan baru, lalu merevisinya. Revisinya menyebut lokasi `l5` yang tidak ada.
- **Anggapan dari luar.** Beberapa tujuan masih menyebut bertahan hidup, walau dunia ini tidak punya ancaman.

## Urutan daftar tindakan

Pada hari 1, A dan C memberi pengamatan yang sama. Hanya urutan tindakan di prompt yang berbeda.

| Hari 1 | A, baku | C, terbalik |
|---|---:|---:|
| Mencoba `set_plan` | 0 dari 10 | 5 dari 10 |
| Memilih `take` | 8 | 2 |

Pada urutan terbalik, `set_plan` naik dari posisi ke-9 menjadi ke-2 dan `take` turun dari posisi ke-4 menjadi ke-7. Ini petunjuk bahwa urutan ikut membentuk pilihan. Belum bisa disebut bukti, karena jawaban model bisa berubah untuk permintaan yang sama dan tidak ada run ulangan sebagai pembanding.

Akibatnya, frekuensi tindakan dari satu urutan prompt belum boleh dibaca sebagai kecenderungan individu.

## Usulan berikutnya

1. Longgarkan batas tujuan dan catatan, misalnya ke 320 karakter, tanpa mengubah pesan dan tanda. Ini mengubah aturan, jadi versinya naik menjadi `natural-2`.
2. Sebut di prompt bahwa `drop` gagal bila lokasi penuh.
3. Undi urutan daftar tindakan per individu per hari dari seed, dan catat urutannya.
4. Jalankan satu dunia dua kali dengan pengaturan sama untuk mengukur seberapa sering jawaban model berubah sendiri.

## Batas

Tiga dunia, lima hari dan satu model. Semua individu memakai model yang sama. Kuota alokasi siklus ini tersisa 90.000 Æ, jadi hanya cukup untuk satu dunia lagi dengan batas 50.000 Æ, atau beberapa dunia dengan batas lebih kecil.

Folder `a`, `b` dan `c` memuat manifest, ringkasan dan riwayat berisi ID dan status. Teks pribadi tetap di database run yang tidak masuk Git.
