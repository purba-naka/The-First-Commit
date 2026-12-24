# Kartu kinerja trial-20261224T172700217442-routine-live

**Jenis tugas** — routine. **Sumber** — keputusan model sungguhan, dari `experiments/exp-20261224T155245-live`.

Berhasil berarti rumah tangga terpenuhi minimal sebanyak kebijakan tanpa LLM terbaik pada situasi yang sama, selama tujuh hari.

| Kandidat | Versi | Sampel | Berhasil | Biaya Æ | Biaya per keberhasilan | Hari kota rata-rata |
|---|---|---:|---:|---:|---:|---:|
| deepseek-v4.1-flash-1214@pasar-id-1 | cosmosin/deepseek-v4.1-flash-1214@2026-12-24+pasar-id-1 | 40 | 100% | 990 | 25 | 67.67 |
| aturan | baseline | 40 | 100% | 0 | 0 | 67.78 |

| Jendela | Pasangan lengkap | Pembanding | Kandidat | Selisih | Gugur |
|---|---:|---:|---:|---:|---|
| 1 | 20 | 100% | 100% | +0 poin | tidak ada |
| 2 | 20 | 100% | 100% | +0 poin | tidak ada |

**Penyebab gagal deepseek-v4.1-flash-1214@pasar-id-1** — tidak ada.

**Jejak hak**

- jendela_dicatat: aturan 100%, deepseek-v4.1-flash-1214@pasar-id-1 100%, memenuhi syarat 1/2
- demosi: aturan 100%, deepseek-v4.1-flash-1214@pasar-id-1 100%, default menjadi aturan

Ambang ini adalah aturan operasional pilot, bukan klaim statistik.
