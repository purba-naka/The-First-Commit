# Verifikasi paket 00 sampai 09

Semua hasil di sini offline. Keputusan di demo Natural berasal dari contoh sintetis `natural_observe_demo`, jadi tidak mengatakan apa pun tentang perilaku model.

- **Revisi acuan**: `69be67562ca92f5cc4fdc377a86bcc1cf6673030`, 405 tes.
- **Tes sekarang**: 692 lulus, 0 gagal, dalam satu proses selama 20 menit 26 detik (`uv run --frozen python -m pytest -q --durations=8`)
- **Panggilan ke provider nyata selama pekerjaan ini**: 0. Pengeluaran siklus tetap 171.410 Æ, sama seperti sebelum mulai, tanpa dana tertahan.

## Perubahan per paket

| Paket | Commit | Isi utama | Kode |
|---|---|---|---|
| 00 | `9d76a3c` | Sidik 10 dunia Lab dan satu rekaman kecil dari kode acuan | `tests/lab_seals.py`, `tests/data/` |
| 01 | `9a4e9d9` | Prompt dipilih menurut fitur, satu body final, jejak konteks per keputusan | `prompts.py`, `audit.py`, `providers/cosmosin.py` |
| 02 | `2f3ef9c` | Tagihan mengikuti bukti, kas dan kuota terpisah, biaya saat itu dan sekarang terpisah | `aether.py`, `gateway.py`, `costs.py` |
| 03 | `9402666` | Hak energi untuk semua pendiri, warisan idempoten, izin API tidak diwariskan | `live.py`, `aether.py` |
| 04 | `e225c40` | Hak model terikat bukti, sumber pemicu terpisah, ukuran mentok `inconclusive` | `routing.py`, `trials.py`, `agents.py`, `selfhood.py` |
| 05–06 | `fd1de9f` | Dua profil dunia, mesin Natural | `worlds/`, `chronos.py`, `replay.py`, `cli.py` |
| 07 | `05387f1` | Tujuan, catatan, prompt, hasil provider, gateway terpisah | `psyche.py`, `providers/natural.py`, `live.py`, `service.py` |
| 08 | `1cd2229` | Riwayat, laporan harian, uji nonintervensi, replay Natural | `observer.py`, `bias.py` |
| 09 | commit yang memuat berkas ini | Wheel dengan skenario, README, panduan, artefak | `pyproject.toml`, `scenario.py`, `README.md` |

Paket 05 dan 06 digabung karena mesin dan dunia barunya saling membutuhkan. Kode 07 dan 08 ikut di commit itu, dan tesnya ada di commit masing-masing.

## T01–T12

| ID | Hasil | Bukti |
|---|---|---|
| T01 | Lulus | `tests/test_lab_regression.py`. 10 dunia Lab identik dengan acuan, lihat [lab_comparisons.csv](lab_comparisons.csv). Semua 341 rekaman lama di `runs/`, `experiments/` dan `trials/` diputar ulang pada salinannya dan cocok. Sembilan arsip sejarah cocok lewat `chronicle verify` |
| T02 | Lulus | `tests/test_context.py`. ID audit dibandingkan dengan JSON yang diterima server tiruan, langsung dan lewat gateway |
| T03 | Lulus | `tests/test_budget.py` dan `test_a_late_answer_is_billed_later_and_never_acts` di `tests/test_psyche.py` |
| T04 | Lulus | `tests/test_inheritance.py`. Dua skenario × 1, 5, 10 pemakai API mencapai hari 120 |
| T05 | Lulus | `tests/test_rights.py`, `tests/test_routing.py`, `tests/test_trials.py`, `tests/test_selfhood.py` |
| T06 | Lulus | `tests/test_world_profiles.py`, 35 tes |
| T07 | Lulus | `tests/test_natural_world.py`, 35 tes |
| T08 | Lulus | `tests/test_psyche.py`, 57 tes |
| T09 | Lulus | `tests/test_natural_observer.py`, 19 tes, dan [bias_checks.md](bias_checks.md) |
| T10 | Lulus | `tests/test_natural_replay.py`, 31 tes |
| T11 | Lulus | `test_t11_thirty_quiet_days_are_a_result_and_no_chance_is_not` |
| T12 | Lulus | `tests/test_package.py`, juga dicoba di environment baru di luar repo |

## Demo

| Dunia | Hari | Event | Hasil | Replay |
|---|---:|---:|---|---|
| `natural-s42-2a7eb862` | 12 + 18 | 1.818 | 300 catatan status, 217 kesempatan, 216 keputusan sah, 1 tertunda | Penuh dan dari hari 12 identik |
| `pasar_fajar_ketat-s42` | 30 | 2.526 | Skor 285/300 | Identik |

**Jejak pilihan, a05 hari 5.** Ia berada di `l0` bersama a01. Tanda a01 dari hari 2 tersedia dan masuk ke permintaannya. Ia memilih `no_op` dan merevisi tujuannya sendiri, `a05-g001`, ke revisi 2. Barang tidak berubah. Hasil hari itu masuk ke permintaannya pada hari 6. Rekaman tidak menunjukkan apakah tanda itu alasannya.

**Jejak kendala, a07 hari 3.** Ia bangun, mengamati, dan mendapat kesempatan `a07-d003-o1`. Jatah energinya ditolak, jadi permintaan tidak dikirim dan tidak ada tindakan. Laporan menyebutnya tertunda, bukan diam.

**Hari audit yang diundi sebelum run**: a01 hari 15. Ia mengirim pesan ke a02. Pesan itu tersedia dan masuk permintaan a02 pada hari 16.

## Mengulang

```bash
natural_runs="$(mktemp -d)"
uv run --frozen first-commit run --runs-dir "$natural_runs" --world natural --guidance observe \
  --mode fixture --fixtures natural_observe_demo --seed 42 --days 30 --seconds-per-day 0 --until 12 \n  --prompt alam-id-1
uv run --frozen first-commit resume --runs-dir "$natural_runs"
uv run --frozen first-commit report --runs-dir "$natural_runs" --agent a07 --day 3
uv run --frozen first-commit replay --runs-dir "$natural_runs" --from-day 12 --offline
uv run --frozen first-commit natural-checks --to hasil-cek
uv run --frozen python -m pytest -q
```

Berkas di folder ini cukup untuk membaca riwayat, tetapi tidak untuk replay. Replay butuh `world.sqlite` di folder run, yang tidak masuk Git. Perintah di atas membuatnya lagi dengan ID dunia yang sama. `--prompt alam-id-1` diperlukan sejak versi 2 menjadi bawaan. Tanpa itu, kejadiannya serupa tetapi ID dunia dan ukuran permintaannya berbeda.

## Artefak

| Berkas | Isi |
|---|---|
| `manifest.json` | Profil, seed, versi aturan, prompt, adapter, tarif, hari audit |
| `checkpoint-d0012.json`, `checkpoint-d0030.json` | Keadaan dunia sesudah hari 12 dan 30 |
| `natural_history.json` | 300 catatan individu-hari |
| `report.json` | Ringkasan dengan pembilang dan penyebut |
| `bias_checks.md` | Uji pengamat dan kontrol sensitivitas |
| `lab_comparisons.csv` | Lab sebelum dan sesudah refaktor |

## Kesiapan live

Belum dinyatakan siap. Adapter Natural sudah diuji dengan server tiruan, belum dengan CosmosIn.

- Batas struktural 300 permintaan. Dengan `deepseek-v4.1-flash-1214`, kasus terburuk 2.023 Æ per permintaan atau 606.900 Æ ($0,6069) untuk 30 hari.
- Pengaturan bawaan, $0,05 dan 5 panggilan per run, hanya menjamin 5 kesempatan.
- Pada 25 Desember 2026, siklus berjalan menyisakan kas 828.590 Æ, tetapi kuota alokasi baru hanya 290.000 Æ. Kasus terburuk 30 hari tidak muat di siklus ini.
- Pada 600 detik per hari, 30 hari butuh 5 jam. Bila semua individu bertanya, tersedia 60 detik per permintaan.

Pemilik perlu menentukan model tetap, batas pengeluaran, batas panggilan dan izin sebelum observasi berbayar.

## Risiko terbuka

- Belum ada bukti bahwa LLM memakai skema Natural dengan baik. Porsi jawaban tidak sah baru diketahui saat uji berbayar.
- Pengaruh urutan opsi belum terukur. Generator contoh tidak membaca urutan opsi.
- Rekonsiliasi dan penghentian darurat belum pernah dicoba dengan CosmosIn sungguhan.
- Pengamat harian menulis ulang seluruh riwayat setiap hari, jadi melambat pada run yang sangat panjang.

## Kembali ke versi lama

Rekaman pasar dari versi lama tetap terbaca di versi baru. Sebaliknya tidak: kode `69be675` menolak rekaman baru karena kolom `world_kind`. Ini sudah dicoba, dan pesannya menyebut kolom itu. Langkah aman ada di [OPERATIONS.md](../../docs/OPERATIONS.md#kembali-ke-versi-program-lama). Ledger biaya terbaru harus dipertahankan.
