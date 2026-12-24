# Kartu kinerja trial-20261224T181420111438-crisis-live

**Jenis tugas** — crisis. **Sumber** — keputusan model sungguhan, dari `experiments/exp-20261224T155245-live`.

Berhasil berarti rumah tangga terpenuhi minimal sebanyak kebijakan tanpa LLM terbaik pada situasi yang sama, selama tujuh hari.

| Kandidat | Versi | Sampel | Berhasil | Biaya Æ | Biaya per keberhasilan | Hari kota rata-rata |
|---|---|---:|---:|---:|---:|---:|
| deepseek-v4.1-flash-1214@pasar-id-1 | cosmosin/deepseek-v4.1-flash-1214@2026-12-24+pasar-id-1 | 40 | 78% | 1225 | 40 | 66.12 |
| deepseek-v4-pro@pasar-id-2 | cosmosin/deepseek-v4-pro@2026-12-24+pasar-id-2 | 40 | 82% | 23061 | 699 | 65.90 |

| Jendela | Pasangan lengkap | Pembanding | Kandidat | Selisih | Gugur |
|---|---:|---:|---:|---:|---|
| 1 | 20 | 75% | 80% | +5 poin | tidak ada |
| 2 | 20 | 80% | 85% | +5 poin | tidak ada |

**Penyebab gagal deepseek-v4.1-flash-1214@pasar-id-1** — kapabilitas 9.
**Penyebab gagal deepseek-v4-pro@pasar-id-2** — kapabilitas 7.

**Jejak hak**

- promosi_ditolak: pilot mencapai 80%, di bawah 90%

Ambang ini adalah aturan operasional pilot, bukan klaim statistik.
