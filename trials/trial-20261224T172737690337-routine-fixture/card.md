# Kartu kinerja trial-20261224T172737690337-routine-fixture

**Jenis tugas** — routine. **Sumber** — fixture, bukan bukti mutu model, dari `experiments/exp-20261224T155245-live`.

Berhasil berarti rumah tangga terpenuhi minimal sebanyak kebijakan tanpa LLM terbaik pada situasi yang sama, selama tujuh hari.

| Kandidat | Versi | Sampel | Berhasil | Biaya Æ | Biaya per keberhasilan | Hari kota rata-rata |
|---|---|---:|---:|---:|---:|---:|
| contoh:bidder | contoh-premium-1+tanpa-prompt | 40 | 100% | 154000 | 3850 | 68.28 |
| contoh:planner | contoh-1+tanpa-prompt | 40 | 100% | 15400 | 385 | 68.28 |

| Jendela | Pasangan lengkap | Pembanding | Kandidat | Selisih | Gugur |
|---|---:|---:|---:|---:|---|
| 1 | 20 | 100% | 100% | +0 poin | tidak ada |
| 2 | 20 | 100% | 100% | +0 poin | tidak ada |

**Penyebab gagal contoh:bidder** — tidak ada.
**Penyebab gagal contoh:planner** — tidak ada.

**Jejak hak**

- jendela_dicatat: contoh:planner 100%, contoh:bidder 100%, memenuhi syarat 1/2
- demosi: contoh:planner 100%, contoh:bidder 100%, default menjadi contoh:planner

Ambang ini adalah aturan operasional pilot, bukan klaim statistik.
