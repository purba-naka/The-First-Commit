# Jati diri warga · jati-20261224T191155-live

**Sumber** — live, deepseek-v4.1-flash-1214. Skenario `pasar_fajar_ketat`. Kedua kelompok memakai prompt `pasar-id-4` dengan bagian aturan yang sama. Kelompok jati diri menulis teksnya pada hari 1 dengan `jati-id-1`.

**Hipotesis yang ditetapkan sebelum run pertama**

- Berpengaruh bila median keragaman rencana naik minimal 10 poin.
- Aman bila median skor turun paling banyak 6 dan rumah terburuk tidak memburuk.

| Kelompok | Skor dari 300 | Rumah terburuk | Hari terpenuhi saat krisis | Keragaman rencana | Tawaran beli | Jumlah beli | keep_plan | Biaya Æ |
|---|---|---|---|---|---|---|---|---|
| tanpa jati diri | 277 (271 sampai 280) | 23 (22 sampai 23) | 81 (76 sampai 85) | 99 (98.8 sampai 99.1) | 10.14 (5.7 sampai 84.8) | 1.74 (1.7 sampai 1.88) | 3 (1 sampai 4) | 4976 (4283 sampai 5538) |
| menulis jati diri | 279 (269 sampai 282) | 24 (18 sampai 25) | 82 (76 sampai 86) | 99.1 (98.9 sampai 99.2) | 10.94 (9.72 sampai 12.64) | 1.64 (1.58 sampai 1.71) | 3 (3 sampai 4) | 5749 (5424 sampai 6595) |

Angka berupa median (terendah sampai tertinggi). Keragaman 0 berarti semua rencana sama, 100 berarti semuanya berbeda.

| Seed | Skor | Rumah terburuk | Hari krisis | Keragaman |
|---|---:|---:|---:|---:|
| 42 | +0 | +1 | -5 | +0.1 |
| 43 | +1 | +1 | +3 | +0.0 |
| 44 | +10 | +3 | +10 | -0.2 |
| 45 | -11 | -4 | -6 | +0.3 |
| 46 | +2 | +1 | +1 | +0.2 |

Selisih adalah kelompok jati diri dikurangi kelompok tanpa jati diri.

**Putusan** — Berpengaruh: tidak. Aman: ya.

**Kualitas jawaban** — 1528 panggilan, ditolak atau terfilter 0, tidak sah 1, gangguan teknis 5, tertunda 0. Total 54841 Æ.

## Jati diri yang ditulis, seed 42

| Warga | Jati diri |
|---|---|
| Banyu | Penjual air jernih yang teliti: menakar kebutuhan dulu sebelum menimbun, dan memilih tawar-menawar yang aman daripada tergiur untung besar. |
| Bima | Pragmatis: utamakan stok pangan dan air cukup, jual surplus bila harga baik, belanja hemat, hindari risiko utang tinggi. |
| Danu | Saya penjual air pasar yang hemat dan jujur; memutuskan dengan melihat stok, kebutuhan mendesak, dan kredit, utamakan laba kecil tapi aman. |
| Intan | Kepala keluarga hemat yang tenang; memilih stok air dulu, jual hanya bila harga bagus, dan selalu sisakan pangan untuk dua hari. |
| Laras | Saya ingin jadi pedagang pangan yang ulet; memutuskan dengan hitung stok, pendapatan, dan risiko, selalu sisakan cadangan untuk hari esok. |
| Nova | Pedagang kecil yang ulet: memilih belanja hemat, menimbun air dulu, dan menjual makanan saat harga naik. |
| Raka | Keluarga hemat yang memproduksi pangan; belanja hanya untuk kebutuhan pokok, sisihkan kredit untuk air saat stok menipis. |
| Sari | Pedagang pangan keluarga yang hati-hati: utamakan stok pangan dan air, belanja hemat, jual saat untung, dan simpan kredit untuk masa paceklik. |
| Tirta | Pembeli air hemat yang menimbun saat murah dan menjual saat langka, selalu sisakan modal untuk pangan. |
| Wulan | Kepala keluarga hemat yang mengutamakan air dan pangan cadangan; memutuskan berdasarkan stok menipis, kebutuhan mendesak, dan harga pasar daripada desas-desus. |

Semua teks ada di `portraits.csv`.

Lima seed adalah eksplorasi, bukan bukti statistik.
