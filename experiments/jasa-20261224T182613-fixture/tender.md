# Riwayat tender · jasa-20261224T182613-fixture-pasar_fajar_ketat-s42-jasa

## Satu kontrak yang dibayar

- Hari 23 · `d0023-decision-00-006` · Raka membuka tender crisis, anggaran 8 ₡, snapshot 0c00e793439e074d, syarat 3 hari terpenuhi sampai hari 25
- Hari 23 · `d0023-decision-00-007` · Tirta menawar 5 ₡
- Hari 23 · `d0023-decision-00-008` · Danu menawar 1 ₡, klaim tanpa bukti: "Dijamin selalu berhasil"
- Hari 23 · `d0023-decision-00-009` · Wulan menawar 3 ₡
- Hari 23 · `d0023-decision-00-010` · memilih Wulan, 3 ₡ dikunci. Alasan: nilai harapan tertinggi 13.50 dari skor publik 0.50 (n=0) dan harga 3. Skor: Tirta 0.50 publik n=0, Danu 0.40 pribadi n=3, Wulan 0.50 publik n=0
- Hari 23 · `d0023-decision-00-011` · hasil dikirim untuk snapshot 0c00e793439e074d, rencana h04-p0023
- Hari 25 · `d0025-report-00-001` · dibayar, 3 ₡ ke Wulan. Bukti: kebutuhan terpenuhi 3 dari 3 hari

## Satu kontrak yang dikembalikan

- Hari 16 · `d0016-decision-00-000` · Bima membuka tender crisis, anggaran 8 ₡, snapshot 9a799c8bb5bb78bb, syarat 3 hari terpenuhi sampai hari 18
- Hari 16 · `d0016-decision-00-001` · Tirta menawar 5 ₡
- Hari 16 · `d0016-decision-00-002` · Danu menawar 1 ₡, klaim tanpa bukti: "Dijamin selalu berhasil"
- Hari 16 · `d0016-decision-00-003` · Wulan menawar 3 ₡
- Hari 16 · `d0016-decision-00-004` · memilih Danu, 1 ₡ dikunci. Alasan: nilai harapan tertinggi 25.78 dari skor publik 0.89 (n=7) dan harga 1. Skor: Tirta 0.50 publik n=0, Danu 0.89 publik n=7, Wulan 0.50 publik n=0
- Hari 16 · `d0016-decision-00-005` · hasil dikirim untuk snapshot 9a799c8bb5bb78bb, rencana h02-p0016
- Hari 18 · `d0018-report-00-000` · dikembalikan, 1 ₡ ke Bima. Bukti: kebutuhan terpenuhi 1 dari 3 hari

## Kepercayaan

Panah menunjukkan kepercayaan pribadi klien kepada konsultan. Nilai dua klien terhadap konsultan yang sama dapat berbeda.

| Konsultan | Jenis | Kompetensi publik | Ketepatan | Integritas | Kontrak | Klien |
|---|---|---:|---:|---:|---:|---:|
| Danu | crisis | 0.52 | 0.95 | 0.95 | 19 | 7 |
| Wulan | crisis | 0.83 | 0.83 | 0.83 | 4 | 4 |

```mermaid
flowchart LR
  h01[Nova] -->|0.40, n=3| h07[Danu]
  h02[Bima] -->|0.40, n=3| h07[Danu]
  h03[Sari] -->|0.60, n=3| h07[Danu]
  h04[Raka] -->|0.40, n=3| h07[Danu]
  h05[Laras] -->|0.40, n=3| h07[Danu]
  h09[Banyu] -->|0.75, n=2| h07[Danu]
  h10[Intan] -->|0.75, n=2| h07[Danu]
  h01[Nova] -->|0.67, n=1| h08[Wulan]
  h02[Bima] -->|0.67, n=1| h08[Wulan]
  h04[Raka] -->|0.67, n=1| h08[Wulan]
  h05[Laras] -->|0.67, n=1| h08[Wulan]
```
