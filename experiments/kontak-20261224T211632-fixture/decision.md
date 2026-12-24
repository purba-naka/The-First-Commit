# Kontak pertama · kontak-20261224T211632-fixture

Hasil fixture. Cara warga menyingkat dan menafsirkan kata berasal dari rumus buatan tangan, jadi angka ini menguji kanal dan ukuran, bukan bahasa ciptaan LLM.

Satu leluhur hidup 29 hari, lalu bercabang menjadi kota berbahasa murah dan mahal yang terpisah 90 hari. Setelah itu tiap pasangan disalin tiga kali: tanpa kontak, kota murah menulis dulu, dan kota mahal menulis dulu, selama 63 hari. Setiap kota punya 80000 Æ. Pasar tidak dipakai, jadi barang hanya berpindah lewat permintaan yang dipahami.

Hipotesis dan ambang ditulis di experiment.json sebelum run.

## Hipotesis

- **Terpenuhi** · Selama terpisah, kota berbahasa mahal memakai lebih sedikit token per maksud yang dipahami, termasuk koreksi, di minimal 80% seed. Hasil: 100%.
- **Terpenuhi** · Selama terpisah, kota berbahasa mahal lebih sering salah paham pada ucapan pertama di minimal 60% seed. Hasil: 80%.
- **Terpenuhi** · Kamus kedua kota lebih mirip setelah kontak daripada pada kontrol di minimal 60% pasangan. Hasil: 80%.
- **Terpenuhi** · Kontak menaikkan skor gabungan kedua kota minimal 3 dibanding kontrol di minimal 60% pasangan. Hasil: 60%.

## Selama terpisah

| Kota | Maksud | Dipahami pada ucapan pertama % | Token per maksud dipahami | Token koreksi | Tak terucap karena energi | Biaya Æ |
|---|---|---|---|---|---|---|
| murah | 300 (300 sampai 300) | 100 (100 sampai 100) | 5.39 (4.86 sampai 5.48) | 0 (0 sampai 0) | 0 (0 sampai 0) | 2951 (2712 sampai 2995) |
| mahal | 300 (300 sampai 300) | 99.7 (98 sampai 100) | 3.85 (3.32 sampai 4.28) | 6 (0 sampai 33) | 0 (0 sampai 0) | 39304 (33864 sampai 43690) |

## Masa kontak

| Kelompok | Kota | Skor | Selisih dari kontrol | Token per maksud dipahami | Tak terucap karena energi | Jarak kamus | Surat dipahami dari yang dibaca |
|---|---|---|---|---|---|---|---|
| kontrol tanpa kontak | murah | 610 (610 sampai 610) | 0 (0 sampai 0) | 4.91 (4.46 sampai 5.17) | 0 (0 sampai 0) | 0.254 (0.155 sampai 0.386) | - |
| kontrol tanpa kontak | mahal | 604 (479 sampai 610) | 0 (0 sampai 0) | 3.16 (2.37 sampai 4.83) | 3 (0 sampai 29) | 0.254 (0.155 sampai 0.386) | - |
| kota murah menulis lebih dulu | murah | 610 (610 sampai 610) | 0 (0 sampai 0) | 4.59 (3.71 sampai 4.78) | 0 (0 sampai 0) | 0.21 (0.1 sampai 0.228) | 36/40 |
| kota murah menulis lebih dulu | mahal | 607 (494 sampai 610) | 3 (-14 sampai 15) | 3.07 (2.33 sampai 4.62) | 2 (0 sampai 27) | 0.21 (0.1 sampai 0.228) | 29/34 |
| kota mahal menulis lebih dulu | murah | 610 (610 sampai 610) | 0 (0 sampai 0) | 4.31 (3.4 sampai 4.5) | 0 (0 sampai 0) | 0.156 (0.074 sampai 0.21) | 33/35 |
| kota mahal menulis lebih dulu | mahal | 610 (542 sampai 610) | 6 (0 sampai 63) | 2.89 (2.27 sampai 4.11) | 1 (0 sampai 22) | 0.156 (0.074 sampai 0.21) | 36/40 |

Skor tertinggi yang mungkin 630 per kota. Jarak kamus sebelum kontak 0.381 (0.354 sampai 0.525). Nol berarti kata kedua kota sama persis.

Perlakuan dan kontrol hanya berbeda pada `speech.contact`. Pasokan, harga token dan versi penutur contoh sama.

Lima seed adalah eksplorasi, bukan bukti statistik.
