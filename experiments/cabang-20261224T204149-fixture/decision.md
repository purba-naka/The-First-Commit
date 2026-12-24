# Satu masa lalu, empat masa depan · cabang-20261224T204149-fixture

Hasil fixture. Sikap politik warga berasal dari rumus buatan tangan, jadi angka ini menguji mesin cabang dan aturan main, bukan pilihan LLM.

Setiap dunia induk memakai cara `pilihan` dari fase 09. Hipotesis dan ambang ditulis di experiment.json sebelum run. Angka berupa median (terendah sampai tertinggi) sejak hari setelah cabang.

## Hipotesis

- **Terpenuhi** · Cabang tanpa perubahan menghasilkan event yang sama persis dengan induknya di semua dunia. Hasil: 100% dunia.
- **Tidak terpenuhi** · Kuorum 30% menghasilkan lebih banyak hukum daripada cabang tetap di minimal 60% dunia. Hasil: 30% dunia.
- **Terpenuhi** · Median selisih skor kuorum terhadap cabang tetap tidak lebih dari 2. Hasil: median selisih +0.
- **Terpenuhi** · Beasiswa lebih merata daripada bagi rata, Gini lebih kecil di minimal 60% dunia. Hasil: 60% dunia.

## pasar_fajar_ketat, cabang setelah hari 10

Skor tertinggi yang mungkin 200.

| Cabang | Kebutuhan terpenuhi | Rumah terburuk | Hukum berlaku | Kalah karena kuorum | Ketimpangan berpikir | Biaya politik Æ |
|---|---|---|---|---|---|---|
| merata · kas dibagi rata mulai hari 11 | 196 (193 sampai 197) | 18 (18 sampai 19) | 2 (2 sampai 2) | 0 (0 sampai 0) | 0.336 (0.162 sampai 0.633) | 0 (0 sampai 0) |
| beasiswa · kas untuk yang paling hemat mulai hari 11 | 196 (193 sampai 197) | 18 (18 sampai 19) | 2 (2 sampai 2) | 0 (0 sampai 0) | 0.278 (0.162 sampai 0.633) | 0 (0 sampai 0) |

## pasar_fajar_ketat, cabang setelah hari 12

Skor tertinggi yang mungkin 180.

| Cabang | Kebutuhan terpenuhi | Rumah terburuk | Hukum berlaku | Kalah karena kuorum | Ketimpangan berpikir | Biaya politik Æ |
|---|---|---|---|---|---|---|
| tetap · tanpa perubahan | 176 (173 sampai 177) | 16 (15 sampai 17) | 1 (0 sampai 2) | 0 (0 sampai 3) | 0.75 (0.6 sampai 0.9) | 1352 (676 sampai 1768) |
| kuorum · kuorum 60% menjadi 30% sebelum voting hari 13 | 176 (173 sampai 177) | 16 (15 sampai 17) | 2 (0 sampai 2) | 0 (0 sampai 2) | 0.75 (0.6 sampai 0.9) | 1352 (676 sampai 1768) |

## pasar_fajar_geser, cabang setelah hari 10

Skor tertinggi yang mungkin 200.

| Cabang | Kebutuhan terpenuhi | Rumah terburuk | Hukum berlaku | Kalah karena kuorum | Ketimpangan berpikir | Biaya politik Æ |
|---|---|---|---|---|---|---|
| merata · kas dibagi rata mulai hari 11 | 185 (185 sampai 187) | 17 (15 sampai 17) | 2 (2 sampai 2) | 0 (0 sampai 0) | 0.66 (0.373 sampai 0.78) | 0 (0 sampai 0) |
| beasiswa · kas untuk yang paling hemat mulai hari 11 | 185 (185 sampai 187) | 17 (15 sampai 17) | 2 (2 sampai 2) | 0 (0 sampai 0) | 0.567 (0.411 sampai 0.78) | 0 (0 sampai 0) |

## pasar_fajar_geser, cabang setelah hari 12

Skor tertinggi yang mungkin 180.

| Cabang | Kebutuhan terpenuhi | Rumah terburuk | Hukum berlaku | Kalah karena kuorum | Ketimpangan berpikir | Biaya politik Æ |
|---|---|---|---|---|---|---|
| tetap · tanpa perubahan | 167 (165 sampai 167) | 15 (15 sampai 15) | 1 (0 sampai 2) | 3 (0 sampai 3) | 0.78 (0.7 sampai 0.85) | 1352 (676 sampai 1664) |
| kuorum · kuorum 60% menjadi 30% sebelum voting hari 13 | 167 (165 sampai 167) | 15 (15 sampai 15) | 1 (0 sampai 2) | 0 (0 sampai 3) | 0.75 (0.614 sampai 0.8) | 1352 (936 sampai 1664) |

## Pemulihan dari salinan bersih

Arsip disalin tanpa folder .git, dibaca ulang, lalu dilanjutkan offline.

- `pasar_fajar_ketat-s42-419d3f9a` dipulihkan dari hari 10 sebagai `pasar_fajar_ketat-s42-8085d20d`, 1794 event, sama persis dengan rekaman asli.
- `pasar_fajar_ketat-s42-63f0989b` dipulihkan dari hari 20 sebagai `pasar_fajar_ketat-s42-44919ac6`, 918 event, sama persis dengan rekaman asli.

Lima seed adalah eksplorasi, bukan bukti statistik.
