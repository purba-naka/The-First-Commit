# Kartu kinerja trial-20261224T181323739728-crisis-live

**Jenis tugas** — crisis. **Sumber** — keputusan model sungguhan, dari `experiments/exp-20261224T155245-live`.

Berhasil berarti rumah tangga terpenuhi minimal sebanyak kebijakan tanpa LLM terbaik pada situasi yang sama, selama tujuh hari.

| Kandidat | Versi | Sampel | Berhasil | Biaya Æ | Biaya per keberhasilan | Hari kota rata-rata |
|---|---|---:|---:|---:|---:|---:|
| deepseek-v4.1-flash-1214@pasar-id-1 | cosmosin/deepseek-v4.1-flash-1214@2026-12-24+pasar-id-1 | 40 | 78% | 1240 | 40 | 65.83 |
| deepseek-v4.1-flash-1214@pasar-id-2 | cosmosin/deepseek-v4.1-flash-1214@2026-12-24+pasar-id-2 | 40 | 80% | 1511 | 47 | 65.67 |

| Jendela | Pasangan lengkap | Pembanding | Kandidat | Selisih | Gugur |
|---|---:|---:|---:|---:|---|
| 1 | 20 | 75% | 80% | +5 poin | tidak ada |
| 2 | 20 | 80% | 80% | +0 poin | invalid 1 |

**Penyebab gagal deepseek-v4.1-flash-1214@pasar-id-1** — kapabilitas 10.
**Penyebab gagal deepseek-v4.1-flash-1214@pasar-id-2** — kapabilitas 8, instruksi 1.

**Jejak hak**

- jendela_dicatat: deepseek-v4.1-flash-1214@pasar-id-2 80%, deepseek-v4.1-flash-1214@pasar-id-1 75%, belum memenuhi syarat
- jendela_dicatat: deepseek-v4.1-flash-1214@pasar-id-2 80%, deepseek-v4.1-flash-1214@pasar-id-1 80%, belum memenuhi syarat

Ambang ini adalah aturan operasional pilot, bukan klaim statistik.
