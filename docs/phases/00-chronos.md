# 00 · CHRONOS · Kalender dan replay

**The First Commit · v0.1 · PR 01**  
[Master plan](../MASTER_PLAN.md) · [Aturan MVP](../PLAN.md) · [Fase 01 →](01-pasar.md)

## Target demo

**Dunia bisa berhenti, dilanjutkan, dan diputar ulang.** Buktikan bahwa mempercepat 30 hari tidak mengubah urutan kejadian. Mulai dari terminal kosong. Tidak perlu akun API.

**Titik awal** — Baca bagian 1–3 PLAN.md. Buat pengujian pertama sebelum memasang adapter provider.

## Aturan implementasi

Satu hari terdiri dari perubahan pasokan, produksi, observasi, keputusan, perdagangan, konsumsi, lalu laporan. Susun antrean berdasarkan (hari, fase, urutan). Setiap kejadian punya ID unik. Efek dan tanda selesai ditulis dalam transaksi yang sama. Waktu UTC hanya mengendalikan pacing dan tagihan. Usia dunia hanya berubah saat antrean maju.

## Urutan pekerjaan

- [x] **00.1** Buat pyproject.toml, src/first_commit, tests, scenarios, .env.example tanpa nilai kunci, dan .gitignore. Pakai Python 3.12+, Pydantic, SQLite, pytest. Siapkan entry point first-commit.
- [x] **00.2** Definisikan WorldState, Event dan RunConfig. Simpan seed, versi aturan, status generator acak, antrean dan posisi log. Pisahkan reducer murni dari I/O.
- [x] **00.3** Implementasikan run, pause, resume, step-day, next-event, run-until, dan replay. Mode fixture menolak jaringan. Gunakan jam palsu untuk tes.
- [x] **00.4** Simpan checkpoint per akhir hari. Setelah crash, baca checkpoint terakhir lalu terapkan hanya event yang belum masuk state. Rekam keputusan eksternal untuk replay berikutnya.

## Uji penerimaan

- [x] **T00.1** 30 hari sekaligus vs 12 hari + restart + 18 hari → state dan urutan event identik setelah metadata waktu nyata dikeluarkan.
- [x] **T00.2** Jalankan seed 42 pada 600 detik/hari dan tanpa jeda → jumlah event sama. Pause tidak mengubah usia atau memicu aksi baru.
- [x] **T00.3** Sisipkan event duplikat dan crash saat transaksi → efek muncul tepat sekali. Replay offline gagal dengan ID yang jelas jika jejak keputusan hilang.
- [x] **T00.4** [Safeguard](../SAFEGUARDS.md) · Restart dan percepatan waktu setelah penolakan → ID keputusan asal tetap tertutup. Replay mereproduksi aksi cadangan tanpa memanggil model.

## Bukti selesai

Demo terminal menjalankan kalender 30 hari dengan 0 panggilan jaringan. Sertakan runs/<id>/manifest.json, events.jsonl dan checkpoint. Target pertama adalah pytest -q tests/test_clock.py.

## Catatan pelaksanaan

- Setiap item antrean ditulis dalam satu transaksi SQLite. Pemulihan membaca checkpoint akhir hari terakhir, lalu menerapkan event sesudahnya.
- Keputusan eksternal ditandai di jurnal sebelum diminta. Jika proses mati sebelum jawaban tersimpan, statusnya menjadi `unknown`, keputusan ditutup dan tidak dikirim ulang.
- Replay menjalankan ulang aturan dengan keputusan rekaman, lalu mencocokkan setiap event. `--from-day` memulai dari checkpoint hari tersebut.

**Berikutnya** — [01 · MARKET · Krisis di Pasar Fajar](01-pasar.md)
