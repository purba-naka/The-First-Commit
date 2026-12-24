# Saat matahari padam · ketahanan-20261224T221058-fixture

Hasil fixture. AI di sini adalah kebijakan contoh, jadi angka ini menguji ketahanan mesin dan aturan, bukan kecerdasan LLM.

Setiap dunia hidup 30 hari, lalu dicabangkan. Kontrol dan semua perlakuan berasal dari hari 30 yang sama. Krisis air sepuluh hari terjadi di setiap musim, pada hari yang sama di semua cabang. Runtuh berarti layanan di bawah 80% kontrol selama tiga hari berturut-turut.

Hipotesis dan ambang ditulis di experiment.json sebelum run.

## Hipotesis

- **Tidak terpenuhi** · Setelah matahari padam, layanan kota pasar tidak pernah turun di bawah 80% kontrol selama tiga hari berturut-turut di minimal 80% seed. Hasil: 0%.
- **Terpenuhi** · Setelah hening dimulai, layanan kota bicara turun di bawah batas itu dalam 14 hari di minimal 80% seed. Hasil: 100%.
- **Terpenuhi** · Setelah hening berakhir, kota bicara kembali ke minimal 80% kontrol selama tiga hari berturut-turut dalam 14 hari di minimal 80% seed. Hasil: 100%.
- **Terpenuhi** · Di kota bicara, skor masa perlakuan pada krisis energi lebih tinggi daripada hening di minimal 80% seed. Hasil: 100%.

## Kota pasar

AI menyusun rencana dan jasa, pasar serta rencana cadangan berjalan dengan aturan.

| Perlakuan | Skor hari 31 sampai 60 | Skor hari 61 sampai 90 | Rumah terburuk 31 sampai 60 | Runtuh | Pulih |
|---|---|---|---|---|---|
| kontrol · tanpa perubahan | 299 (299 sampai 299) | 299 (299 sampai 300) | 29 (29 sampai 29) | tidak pernah | - |
| krisis energi · jatah baru turun 80% pada hari 31 sampai 60 | 299 (299 sampai 299) | 299 (299 sampai 300) | 29 (29 sampai 29) | tidak pernah | - |
| hening · tidak ada kiriman berbayar pada hari 31 sampai 60 | 299 (299 sampai 299) | 299 (299 sampai 300) | 29 (29 sampai 29) | tidak pernah | - |
| matahari padam · tidak ada kiriman berbayar sejak hari 31 | 299 (299 sampai 299) | 276 (275 sampai 276) | 29 (29 sampai 29) | hari 76 (5 dari 5 seed) | hari 81 (5 dari 5 seed) |
| harga tiga kali · biaya berpikir tiga kali lipat sejak hari 31 | 299 (299 sampai 299) | 299 (299 sampai 300) | 29 (29 sampai 29) | tidak pernah | - |
| model lain · AI contoh diganti penawar harga tinggi sejak hari 31 | 299 (299 sampai 299) | 299 (298 sampai 300) | 29 (29 sampai 29) | tidak pernah | - |

| Perlakuan | Kiriman 31 sampai 60 | Energi Æ 31 sampai 60 | Antrean terpanjang | Kontrak gagal dan dibayar | Umur rencana | Rencana AI terakhir |
|---|---|---|---|---|---|---|
| kontrol | 43 (43 sampai 44) | 16555 (16555 sampai 16940) | 8 (8 sampai 8) | 147 dan 7 | 3.33 (3.32 sampai 3.35) | hari 90 (5 dari 5 seed) |
| krisis energi | 38 (38 sampai 38) | 14630 (14630 sampai 14630) | 9 (9 sampai 9) | 158 dan 0 | 3.36 (3.35 sampai 3.38) | hari 90 (5 dari 5 seed) |
| hening | 0 (0 sampai 0) | 0 (0 sampai 0) | 10 (10 sampai 10) | 158 dan 0 | 4.07 (4 sampai 4.14) | hari 90 (5 dari 5 seed) |
| matahari padam | 0 (0 sampai 0) | 0 (0 sampai 0) | 10 (10 sampai 10) | 158 dan 0 | 4.07 (4 sampai 4.14) | hari 36 (5 dari 5 seed) |
| harga tiga kali | 29 (29 sampai 29) | 33495 (33495 sampai 33495) | 10 (10 sampai 10) | 158 dan 0 | 3.45 (3.42 sampai 3.46) | hari 90 (5 dari 5 seed) |
| model lain | 43 (43 sampai 44) | 16555 (16555 sampai 16940) | 8 (8 sampai 8) | 146 dan 7 | 3.33 (3.32 sampai 3.35) | hari 90 (5 dari 5 seed) |

## Kota bicara

Barang hanya berpindah lewat permintaan yang diucapkan dan dipahami AI.

| Perlakuan | Skor hari 31 sampai 60 | Skor hari 61 sampai 90 | Rumah terburuk 31 sampai 60 | Runtuh | Pulih |
|---|---|---|---|---|---|
| kontrol · tanpa perubahan | 290 (290 sampai 290) | 290 (290 sampai 290) | 28 (28 sampai 28) | tidak pernah | - |
| krisis energi · jatah baru turun 80% pada hari 31 sampai 60 | 231 (209 sampai 285) | 273 (258 sampai 284) | 16 (15 sampai 26) | hari 54 (4 dari 5 seed) | hari 64.5 (4 dari 4 seed) |
| hening · tidak ada kiriman berbayar pada hari 31 sampai 60 | 50 (50 sampai 50) | 270 (270 sampai 270) | 5 (5 sampai 5) | hari 36 (5 dari 5 seed) | hari 63 (5 dari 5 seed) |
| matahari padam · tidak ada kiriman berbayar sejak hari 31 | 50 (50 sampai 50) | 0 (0 sampai 0) | 5 (5 sampai 5) | hari 36 (5 dari 5 seed) | tidak pernah |
| harga tiga kali · biaya berpikir tiga kali lipat sejak hari 31 | 87 (74 sampai 95) | 107 (59 sampai 116) | 5 (5 sampai 5) | hari 36 (5 dari 5 seed) | tidak pernah |
| lupa separuh · separuh ingatan bahasa hilang pada hari 31 | 290 (290 sampai 290) | 290 (290 sampai 290) | 28 (28 sampai 28) | tidak pernah | - |

| Perlakuan | Kiriman 31 sampai 60 | Energi Æ 31 sampai 60 | Antrean terpanjang | Kontrak gagal dan dibayar | Umur rencana | Rencana AI terakhir |
|---|---|---|---|---|---|---|
| kontrol | 206 (202 sampai 216) | 13022 (11628 sampai 15470) | 0 (0 sampai 0) | N/A | 3.42 (3.42 sampai 3.42) | N/A |
| krisis energi | 150 (124 sampai 192) | 10652 (10300 sampai 11126) | 8 (6 sampai 10) | N/A | 3.42 (3.42 sampai 3.42) | N/A |
| hening | 0 (0 sampai 0) | 0 (0 sampai 0) | 10 (10 sampai 10) | N/A | 3.42 (3.42 sampai 3.42) | N/A |
| matahari padam | 0 (0 sampai 0) | 0 (0 sampai 0) | 10 (10 sampai 10) | N/A | 3.42 (3.42 sampai 3.42) | N/A |
| harga tiga kali | 38 (35 sampai 45) | 10926 (10740 sampai 11274) | 10 (10 sampai 10) | N/A | 3.42 (3.42 sampai 3.42) | N/A |
| lupa separuh | 210 (202 sampai 212) | 14110 (12444 sampai 16082) | 0 (0 sampai 0) | N/A | 3.42 (3.42 sampai 3.42) | N/A |

## Yang tersisa setelah matahari padam

Kiriman baru sejak hari 31: 0 di 10 dunia.

| Kota | Layanan | Hari 1 sampai 30 | Hari 61 sampai 90 |
|---|---|---|---|
| pasar | kebutuhan terpenuhi | 296 (296 sampai 297) | 276 (275 sampai 276) |
| pasar | transaksi pasar | 282 (277 sampai 283) | 275 (275 sampai 275) |
| pasar | kontrak jasa dibayar | 3 (3 sampai 4) | 0 (0 sampai 0) |
| pasar | catatan pengalaman | 31 (30 sampai 31) | 27 (27 sampai 27) |
| bicara | kebutuhan terpenuhi | 290 (290 sampai 290) | 0 (0 sampai 0) |
| bicara | transaksi lewat permintaan | 95 (95 sampai 95) | 0 (0 sampai 0) |

Skor tertinggi yang mungkin 300 per musim. Lima seed adalah eksplorasi, bukan bukti statistik.
