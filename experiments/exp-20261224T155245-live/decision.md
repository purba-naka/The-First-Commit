# Eksperimen exp-20261224T155245-live

**Sumber keputusan** — live, deepseek-v4.1-flash-1214, prompt pasar-id-1. Rancangan dan ambang disimpan di `experiment.json` sebelum run pertama.

**Hipotesis** — C menghemat minimal 25% biaya dibanding B, skor turun paling banyak 6 dari 300, dan rumah terburuk tidak memburuk.

## pasar_fajar_geser

Angka adalah median (terendah sampai tertinggi) antar seed.

| Kelompok | Skor dari 300 | Rumah terburuk | Biaya Æ | Panggilan | Diganti cadangan |
|---|---|---|---|---|---|
| A · aturan tetap | 284 (283 sampai 285) | 26 (26 sampai 27) | 0 (0 sampai 0) | 0 (0 sampai 0) | N/A |
| B · bertanya tiap hari | 277 (276 sampai 282) | 23 (23 sampai 25) | 6384 (6115 sampai 6586) | 300 (300 sampai 300) | 1/1500 |
| C · rencana sampai 7 hari | 282 (279 sampai 282) | 25 (24 sampai 26) | 2891 (2754 sampai 3146) | 88 (84 sampai 96) | 0/446 |

| Seed | Penghematan C | Selisih skor C − B | Selisih rumah terburuk | Memenuhi hipotesis |
|---|---:|---:|---:|---|
| 42 | 56.1% | +0 | +0 | ya |
| 43 | 54.6% | +2 | +2 | ya |
| 44 | 57.2% | +6 | +3 | ya |
| 45 | 50.7% | -3 | -1 | tidak |
| 46 | 51.3% | +6 | +2 | ya |

**Putusan hipotesis** — Didukung untuk sampel ini.

**Keputusan lanjut** — Pertahankan aturan untuk skenario ini. Tidak ada kelompok LLM dengan median skor di atas aturan tetap.

**Kualitas jawaban** — Ditolak atau terfilter 0/1946, blokir lokal 0, tidak sah 1, gangguan teknis 0, tertunda karena anggaran 0.

## pasar_fajar_ketat

Angka adalah median (terendah sampai tertinggi) antar seed.

| Kelompok | Skor dari 300 | Rumah terburuk | Biaya Æ | Panggilan | Diganti cadangan |
|---|---|---|---|---|---|
| A · aturan tetap | 285 (285 sampai 285) | 27 (26 sampai 27) | 0 (0 sampai 0) | 0 (0 sampai 0) | N/A |
| B · bertanya tiap hari | 286 (283 sampai 286) | 25 (24 sampai 26) | 6120 (5858 sampai 6307) | 300 (300 sampai 300) | 0/1500 |
| C · rencana sampai 7 hari | 284 (280 sampai 289) | 25 (24 sampai 26) | 3043 (2806 sampai 3147) | 90 (86 sampai 96) | 0/451 |

| Seed | Penghematan C | Selisih skor C − B | Selisih rumah terburuk | Memenuhi hipotesis |
|---|---:|---:|---:|---|
| 42 | 49.4% | +6 | +1 | ya |
| 43 | 53.7% | +0 | +0 | ya |
| 44 | 51.0% | -2 | +0 | ya |
| 45 | 52.1% | -2 | +0 | ya |
| 46 | 48.7% | -6 | -1 | tidak |

**Putusan hipotesis** — Didukung untuk sampel ini.

**Keputusan lanjut** — Perbaiki C sebelum dipakai. B memperoleh median skor tertinggi.

**Kualitas jawaban** — Ditolak atau terfilter 0/1951, blokir lokal 0, tidak sah 0, gangguan teknis 0, tertunda karena anggaran 0.

**Total biaya** — 91796 Æ final dan 0 Æ tertahan, setara $0.091796.

Lima seed adalah eksplorasi, bukan bukti statistik.
