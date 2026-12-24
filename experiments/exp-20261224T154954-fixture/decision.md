# Eksperimen exp-20261224T154954-fixture

**Sumber keputusan** — fixture. Rancangan dan ambang disimpan di `experiment.json` sebelum run pertama.

**Hipotesis** — C menghemat minimal 25% biaya dibanding B, skor turun paling banyak 6 dari 300, dan rumah terburuk tidak memburuk.

Hasil fixture hanya menguji mesin eksperimen. Jangan menyimpulkan mutu model dari angka ini.

## pasar_fajar

Angka adalah median (terendah sampai tertinggi) antar seed.

| Kelompok | Skor dari 300 | Rumah terburuk | Biaya Æ | Panggilan | Diganti cadangan |
|---|---|---|---|---|---|
| A · aturan tetap | 300 (300 sampai 300) | 30 (30 sampai 30) | 0 (0 sampai 0) | 0 (0 sampai 0) | N/A |
| B · bertanya tiap hari | 300 (300 sampai 300) | 30 (30 sampai 30) | 38500 (38500 sampai 38500) | 100 (100 sampai 100) | 1000/1500 |
| C · rencana sampai 7 hari | 300 (300 sampai 300) | 30 (30 sampai 30) | 23100 (23100 sampai 23100) | 60 (60 sampai 60) | 0/300 |

| Seed | Penghematan C | Selisih skor C − B | Selisih rumah terburuk | Memenuhi hipotesis |
|---|---:|---:|---:|---|
| 42 | 40.0% | +0 | +0 | ya |
| 43 | 40.0% | +0 | +0 | ya |
| 44 | 40.0% | +0 | +0 | ya |
| 45 | 40.0% | +0 | +0 | ya |
| 46 | 40.0% | +0 | +0 | ya |

**Putusan hipotesis** — Didukung untuk sampel ini.

**Keputusan lanjut** — Pertahankan aturan untuk skenario ini. Tidak ada kelompok LLM dengan median skor di atas aturan tetap.

**Kualitas jawaban** — Ditolak atau terfilter 0/800, blokir lokal 0, tidak sah 0, gangguan teknis 0, tertunda karena anggaran 1000.

## pasar_fajar_geser

Angka adalah median (terendah sampai tertinggi) antar seed.

| Kelompok | Skor dari 300 | Rumah terburuk | Biaya Æ | Panggilan | Diganti cadangan |
|---|---|---|---|---|---|
| A · aturan tetap | 284 (283 sampai 285) | 26 (26 sampai 27) | 0 (0 sampai 0) | 0 (0 sampai 0) | N/A |
| B · bertanya tiap hari | 294 (294 sampai 294) | 28 (28 sampai 28) | 38500 (38500 sampai 38500) | 100 (100 sampai 100) | 1000/1500 |
| C · rencana sampai 7 hari | 285 (285 sampai 285) | 27 (27 sampai 27) | 30800 (30800 sampai 30800) | 80 (80 sampai 80) | 200/600 |

| Seed | Penghematan C | Selisih skor C − B | Selisih rumah terburuk | Memenuhi hipotesis |
|---|---:|---:|---:|---|
| 42 | 20.0% | -9 | -1 | tidak |
| 43 | 20.0% | -9 | -1 | tidak |
| 44 | 20.0% | -9 | -1 | tidak |
| 45 | 20.0% | -9 | -1 | tidak |
| 46 | 20.0% | -9 | -1 | tidak |

**Putusan hipotesis** — B dan C sama-sama mentok anggaran, bandingkan skor pada biaya tetap.

**Keputusan lanjut** — Perbaiki C sebelum dipakai. B memperoleh median skor tertinggi.

**Kualitas jawaban** — Ditolak atau terfilter 0/900, blokir lokal 0, tidak sah 0, gangguan teknis 0, tertunda karena anggaran 1200.

## pasar_fajar_ketat

Angka adalah median (terendah sampai tertinggi) antar seed.

| Kelompok | Skor dari 300 | Rumah terburuk | Biaya Æ | Panggilan | Diganti cadangan |
|---|---|---|---|---|---|
| A · aturan tetap | 285 (285 sampai 285) | 27 (26 sampai 27) | 0 (0 sampai 0) | 0 (0 sampai 0) | N/A |
| B · bertanya tiap hari | 299 (297 sampai 300) | 29 (28 sampai 30) | 38500 (38500 sampai 38500) | 100 (100 sampai 100) | 1000/1500 |
| C · rencana sampai 7 hari | 296 (296 sampai 297) | 29 (28 sampai 29) | 30030 (30030 sampai 30415) | 78 (78 sampai 79) | 3/395 |

| Seed | Penghematan C | Selisih skor C − B | Selisih rumah terburuk | Memenuhi hipotesis |
|---|---:|---:|---:|---|
| 42 | 21.0% | -3 | +0 | tidak |
| 43 | 21.0% | -3 | +0 | tidak |
| 44 | 22.0% | -3 | -1 | tidak |
| 45 | 22.0% | -1 | +0 | tidak |
| 46 | 22.0% | +0 | +0 | tidak |

**Putusan hipotesis** — Tidak didukung.

**Keputusan lanjut** — Perbaiki C sebelum dipakai. B memperoleh median skor tertinggi.

**Kualitas jawaban** — Ditolak atau terfilter 0/892, blokir lokal 0, tidak sah 0, gangguan teknis 0, tertunda karena anggaran 1003.

**Total biaya** — 997920 Æ final dan 0 Æ tertahan, semuanya sintetis.

Lima seed adalah eksplorasi, bukan bukti statistik.
