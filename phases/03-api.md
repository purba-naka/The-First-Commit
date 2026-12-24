# 03 · CORTEX · Keputusan API pertama

**The First Commit · v0.1 · PR 04**  
[Master plan](../MASTER_PLAN.md) · [Aturan MVP](../PLAN.md) · [← Fase 02](02-aether.md) · [Fase 04 →](04-eksperimen.md)

## Target demo

**Satu keputusan provider bisa ditelusuri tanpa tagihan replay.** Sambungkan satu model murah dan ukur biaya satu keputusan yang valid. Seluruh LLM, termasuk evaluator dan embedding bila kelak dipakai, berasal dari API pihak ketiga.

**Bekal dari fase 02** — Reservasi membatasi seluruh panggilan dan timeline.

## Aturan implementasi

Kontrak adapter adalah decide(observation, limits) → outcome, decision?, usage?, provider_request_id?. Batasi respons pada JSON set_plan atau keep_plan. Engine memeriksa tipe, kepemilikan, versi observasi, masa berlaku dan kemampuan mengeksekusi aksi. Jangan berikan akses shell, URL bebas, database biaya atau kunci API kepada agent.

## Provider terpilih · CosmosIn

Diperiksa 24 Desember 2026 dari [dokumentasi CosmosIn](https://docs.cosmosin.io/en).

- **Akses** — `https://api.cosmosin.io/v1`, format OpenAI chat completions. Daftar model dan harga dapat dibaca tanpa key di `/v1/models`. Periksa ulang harganya sebelum tiap run live.
- **Batas biaya** — Saldo prabayar dan spend limit per key. Pemakaian dapat melewati limit paling banyak sebesar satu permintaan. Jika saldo kurang, gateway mengecilkan `max_tokens`, sehingga jawaban dapat terpotong dengan `finish_reason` `length`.
- **Pengiriman ulang** — Gateway mengulang ke model yang sama sebelum jawaban dimulai dan tidak menagih dua kali. Kirim `Idempotency-Key` dari attempt_id. Matikan retry di sisi klien.
- **Timeout klien** — Model tetap menyelesaikan jawaban dan ditagih. Tahan reservasi, lalu rekonsiliasi lewat `/v1/generation`.
- **Sinyal blokir** — `content_blocked` dan `content_policy_violation` pada HTTP 400 dipetakan ke `filtered`. Error 5xx tidak ditagih.
- **Data** — Model ZDR dilayani penyedia berkontrak tanpa penyimpanan. Model `:eco` dan semua model GPT memakai kapasitas gabungan pihak ketiga tanpa ZDR. Pakai data sintetis.
- **Belum pasti** — Asal kapasitas gabungan tidak dapat diverifikasi, jadi jangan menyimpulkan mutu model resmi dari hasilnya. Cara mematikan reasoning baru terbukti untuk `deepseek-v4.1-flash-1214`. Model lain perlu diuji sendiri.

## Urutan pekerjaan

- [x] **03.1** Daftarkan provider, model_id, versi tarif, tanggal verifikasi, batas token dan kebijakan data. Gunakan key proyek terpisah dari environment gateway. Nonaktifkan retry SDK dan perpindahan model otomatis.
- [x] **03.2** Buat mode fixture, replay dan live yang harus dipilih eksplisit. Mock respons valid, JSON rusak, HTTP 429 dan timeout. Simpan metadata yang disanitasi, penggunaan aktual dan alasan singkat keputusan.
- [x] **03.3** Gabungkan pemicu per agent per hari. Saat tenggat nyata terlewati, pakai rencana valid atau fallback. Rekonsiliasi respons terlambat tanpa menerapkan tindakan kedaluwarsa.
- [x] **03.4** Setelah pemilik menetapkan cap dan mengaktifkan live, batasi uji awal pada $0,05 atau lima panggilan, mana lebih dulu. Sisihkan biaya dari budget global. Cocokkan data provider sebelum melanjutkan.
- [x] **03.5** Peta sinyal resmi tiap adapter ke outcome sebelum membaca JSON. Rekam versi pemetaan dan uji daftar fixture safeguard sebelum mengaktifkan live.

## Uji penerimaan

- [x] **T03.1** Tanpa kredensial, harga pasti, atau cap aktif → tidak ada pengiriman. Replay tetap berjalan tanpa kunci.
- [x] **T03.2** Respons berisi perintah tambahan atau nilai negatif → ditolak, fallback tercatat, biaya tetap diselesaikan.
- [x] **T03.3** Putar ulang keputusan valid dari checkpoint → transaksi sama dan jumlah tagihan tetap. Pastikan log tidak mengandung secret.
- [x] **T03.4** [Safeguard](../SAFEGUARDS.md) · HTTP 200 berisi penolakan, streaming terfilter, 429 dan timeout → outcome terpisah. Tidak ada aksi dari keluaran terblokir, pengiriman ulang, atau perpindahan provider.

## Bukti selesai

Laporkan dua status terpisah, adapter lulus mock dan verifikasi live. Selama live belum diaktifkan, lanjutkan pengembangan offline dan jangan menyatakan biaya provider telah tervalidasi.

## Catatan pelaksanaan

- **Status adapter** — Lulus uji offline dengan server HTTP tiruan. Pemetaan sinyal `cosmosin-1` memeriksa status dan `finish_reason` sebelum membaca isi. Adapter tidak memakai streaming.
- **Status live** — Terverifikasi 24 Desember 2026 untuk `deepseek-v4.1-flash-1214`, lima panggilan, prompt `pasar-id-1`. Total 201 Æ, sama persis dengan penurunan saldo CosmosIn. Rata-rata 40 Æ per keputusan, sekitar 540 token masuk dan 67 keluar, tanpa token reasoning.
- **Gangguan nyata** — Proses dihentikan saat panggilan kedua berjalan. Setelah dilanjutkan, keputusan itu menjadi `unknown`, tidak dikirim ulang dan dananya ditahan. `first-commit reconcile` menemukan biaya 36 Æ memakai kunci permintaan milik kita.
- **Hasil dunia** — Skor 284/300, sedangkan kebijakan pembanding 285/300 pada seed yang sama. Satu seed dan satu rumah tangga belum cukup untuk menyimpulkan apa pun.
- **Pengaktifan** — `--mode live` dan `FIRST_COMMIT_LIVE=on` harus ada bersamaan. Harga diperiksa ulang sebelum run dibuat. Error key, saldo atau parameter menghentikan semua pengiriman sampai `allow-paid`.
- **Batas saat ini** — Laporan run memakai biaya yang diketahui saat keputusan dibuat. Biaya yang direkonsiliasi belakangan hanya muncul di `first-commit billing`.

**Berikutnya** — [04 · Eksperimen pertama · Harga sebuah rencana](04-eksperimen.md)
