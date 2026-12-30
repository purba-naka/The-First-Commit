# The First Commit

Simulasi kecil tentang individu yang punya waktu, lingkungan dan energi berpikir terbatas. Ada dua dunia yang berbagi mesin waktu, buku biaya dan replay yang sama.

| Dunia | Isi | Untuk apa |
|---|---|---|
| `laboratory` | Pasar Fajar: produksi, harga, kontrak, krisis, silsilah, senat | Menguji hipotesis dengan aturan dan pembanding yang jelas |
| `natural` | Lima lokasi, air, serat, sepuluh individu tanpa peran atau misi | Mengamati apa yang dipilih individu bila tidak diarahkan |

Dunia natural tidak punya skor, hadiah atau tujuan awal. Individu yang diam selama 30 hari adalah hasil yang sah.

## Coba tanpa biaya

Butuh Python 3.12+ dan [uv](https://docs.astral.sh/uv/). Semua perintah di bagian ini offline. Keputusannya berasal dari contoh sintetis, bukan dari model.

```bash
uv sync --frozen
uv run --frozen first-commit run --world natural --guidance observe --mode fixture \
  --fixtures natural_observe_demo --seed 42 --days 30 --until 12
uv run --frozen first-commit resume
uv run --frozen first-commit report
uv run --frozen first-commit replay --offline
```

Run tersimpan di `runs/`. Setiap perintah memakai run terbaru, kecuali diberi `--run NAMA`.

Untuk pasar:

```bash
uv run --frozen first-commit run --scenario pasar_fajar_ketat --memory
uv run --frozen first-commit report --agent h01 --day 11
```

## Membaca satu hari milik satu individu

```bash
uv run --frozen first-commit report --agent a03 --day 3
```

| Baris | Arti |
|---|---|
| `tersedia` | Apa yang ada di lokasinya pagi itu, dengan ID setiap tanda, pesan, tujuan dan catatan |
| `kesempatan` | Apakah ia boleh memutuskan, dan siapa yang memicunya: pilihannya sendiri atau kalender |
| `permintaan` | ID yang benar-benar masuk ke permintaan, apakah permintaan itu terkirim, dan apakah ada bukti model memprosesnya |
| `keputusan` | Hasil, alasan kegagalan, dan pilihan yang sah |
| `tindakan`, `akibat` | Yang benar-benar terjadi, dari keputusan baru atau rencana lama |
| `kontak` | Tanda atau pesan yang tersedia bagi orang lain, masuk permintaannya, dan tindakannya hari itu |
| `berikutnya` | Kapan hasil hari ini masuk ke permintaan berikutnya |
| `belum tahu` | Yang tidak bisa disimpulkan dari rekaman |

Individu yang kehabisan jatah berstatus tertunda. Itu tidak pernah dihitung sebagai pilihan diam. Riwayat lengkap ada di `natural_history.json` di folder run, berisi ID dan status tanpa teks pribadi.

## Yang didukung tiap dunia

| Fitur | `laboratory` | `natural` |
|---|---|---|
| `run`, `resume`, `pause`, `step-day`, `next-event`, `run-until` | ya | ya |
| `report`, `replay`, `billing`, `backup`, `restore-backup` | ya | ya |
| `estimate`, `natural-checks` | tidak | ya |
| `fork`, `compare`, `chronicle`, `pair`, `laws`, `family`, `stories`, `contracts` | ya | ditolak sebelum ada yang berubah |
| Skenario, kebijakan, strategi, routing, skill, memori otomatis, kelahiran | ya | ditolak sebelum run dibuat |
| `--guidance gentle` | tidak | belum tersedia |
| `--mode live` | ya, dengan izin | ya, dengan izin. Baru [tiga uji pendek](experiments/natural-llm-3-20261225-live/hasil.md) dan [satu observasi 30 hari](experiments/natural-observasi-30-live/hasil.md) |

## Tes

```bash
uv run --frozen python -m pytest -q
uv run --frozen first-commit natural-checks --to hasil-cek
```

Tes tidak pernah menghubungi provider. `natural-checks` menjalankan dunia yang sama dengan pengamat mati, hidup, diubah dan rusak, lalu membandingkan semua keputusan, urutan dan biaya.

## Mode berbayar

Mode live mati secara bawaan dan bisa menagih uang nyata. Sebelum memakainya, baca [OPERATIONS.md](docs/OPERATIONS.md) dan hitung kasus terburuk tanpa mengirim apa pun:

```bash
uv run --frozen first-commit estimate --days 30
```

## Server

`first-commit keep` menjaga satu dunia natural agar hidup terus: satu hari simulasi per interval, berhenti menunggu bila jatah kurang, dan mengisi ulang energi setiap siklus biaya. Cara memasangnya di Ubuntu ada di [deploy/VPS.md](deploy/VPS.md).

## Struktur folder

| Folder | Isi |
|---|---|
| `src/first_commit/` | Program |
| `tests/` | Tes offline |
| `docs/` | Rancangan, panduan operasi dan catatan tiap fase |
| `deploy/` | Pemasangan dan layanan di server |
| `scenarios/` | Skenario, contoh keputusan dan skill yang dibaca program |
| `akasha/` | Katalog skill dan hasil verifikasinya |
| `routing/` | Hak pemakaian model |
| `trials/`, `experiments/` | Rancangan dan hasil uji |
| `runs/`, `private/` | Rekaman dan ledger lokal, tidak masuk Git |

Nama folder data adalah lokasi bawaan perintah `first-commit`. Jangan dipindah tanpa mengubah programnya.

## Dokumen

- [OPERATIONS.md](docs/OPERATIONS.md): menjalankan, menghentikan, backup dan pemulihan.
- [SAFEGUARDS.md](docs/SAFEGUARDS.md): batas biaya, privasi dan penolakan model.
- [MASTER_PLAN.md](docs/MASTER_PLAN.md) dan [phases/](docs/phases/): rancangan dan catatan pelaksanaan Laboratory.
- [phases/14-natural.md](docs/phases/14-natural.md): aturan dunia Natural, keputusan desain dan hasil verifikasi.
