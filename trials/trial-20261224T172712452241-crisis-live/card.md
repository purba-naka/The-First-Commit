# Kartu kinerja trial-20261224T172712452241-crisis-live

**Jenis tugas** — crisis. **Sumber** — keputusan model sungguhan, dari `experiments/exp-20261224T155245-live`.

Berhasil berarti rumah tangga terpenuhi minimal sebanyak kebijakan tanpa LLM terbaik pada situasi yang sama, selama tujuh hari.

| Kandidat | Versi | Sampel | Berhasil | Biaya Æ | Biaya per keberhasilan | Hari kota rata-rata |
|---|---|---:|---:|---:|---:|---:|
| deepseek-v4.1-flash-1214@pasar-id-1 | cosmosin/deepseek-v4.1-flash-1214@2026-12-24+pasar-id-1 | 40 | 78% | 1225 | 40 | 66.12 |
| aturan | baseline | 40 | 75% | 0 | 0 | 66.10 |

| Jendela | Pasangan lengkap | Pembanding | Kandidat | Selisih | Gugur |
|---|---:|---:|---:|---:|---|
| 1 | 20 | 75% | 75% | +0 poin | tidak ada |
| 2 | 20 | 80% | 75% | -5 poin | tidak ada |

**Penyebab gagal deepseek-v4.1-flash-1214@pasar-id-1** — kapabilitas 9.

**Jejak hak**

- jendela_dicatat: aturan 75%, deepseek-v4.1-flash-1214@pasar-id-1 75%, belum memenuhi syarat
- jendela_dicatat: aturan 75%, deepseek-v4.1-flash-1214@pasar-id-1 80%, belum memenuhi syarat

Ambang ini adalah aturan operasional pilot, bukan klaim statistik.
