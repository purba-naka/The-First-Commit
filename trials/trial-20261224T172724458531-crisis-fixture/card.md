# Kartu kinerja trial-20261224T172724458531-crisis-fixture

**Jenis tugas** — crisis. **Sumber** — fixture, bukan bukti mutu model, dari `experiments/exp-20261224T155245-live`.

Berhasil berarti rumah tangga terpenuhi minimal sebanyak kebijakan tanpa LLM terbaik pada situasi yang sama, selama tujuh hari.

| Kandidat | Versi | Sampel | Berhasil | Biaya Æ | Biaya per keberhasilan | Hari kota rata-rata |
|---|---|---:|---:|---:|---:|---:|
| contoh:baseline | contoh-1+tanpa-prompt | 40 | 80% | 15400 | 481 | 65.90 |
| contoh:bidder | contoh-premium-1+tanpa-prompt | 40 | 100% | 154000 | 3850 | 65.67 |

| Jendela | Pasangan lengkap | Pembanding | Kandidat | Selisih | Gugur |
|---|---:|---:|---:|---:|---|
| 1 | 20 | 80% | 100% | +20 poin | tidak ada |
| 2 | 20 | 80% | 100% | +20 poin | tidak ada |

**Penyebab gagal contoh:baseline** — kapabilitas 8.
**Penyebab gagal contoh:bidder** — tidak ada.

**Jejak hak**

- promosi: contoh:bidder boleh dipakai 5 keputusan, unggul 20 dan 20 poin

Ambang ini adalah aturan operasional pilot, bukan klaim statistik.
