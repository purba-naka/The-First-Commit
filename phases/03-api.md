# 03 · CORTEX · Keputusan API pertama

**The First Commit · v0.1 · PR 04**  
[Master plan](../MASTER_PLAN.md) · [Aturan MVP](../PLAN.md) · [← Fase 02](02-aether.md) · [Fase 04 →](04-eksperimen.md)

## Target demo

**Satu keputusan provider bisa ditelusuri tanpa tagihan replay.** Sambungkan satu model murah dan ukur biaya satu keputusan yang valid. Seluruh LLM, termasuk evaluator dan embedding bila kelak dipakai, berasal dari API pihak ketiga.

**Bekal dari fase 02** — Reservasi membatasi seluruh panggilan dan timeline.

## Aturan implementasi

Kontrak adapter adalah decide(observation, limits) → outcome, decision?, usage?, provider_request_id?. Batasi respons pada JSON set_plan atau keep_plan. Engine memeriksa tipe, kepemilikan, versi observasi, masa berlaku dan kemampuan mengeksekusi aksi. Jangan berikan akses shell, URL bebas, database biaya atau kunci API kepada agent.

## Provider terpilih · CosmosIn

Diperiksa 24 Desember 2026 dari [dokumentasi CosmosIn](https://docs.cosmosin.io/en). Belum ada uji live.

- **Akses** — `https://api.cosmosin.io/v1`, format OpenAI chat completions. Daftar model dan harga dapat dibaca tanpa key di `/v1/models`. Periksa ulang harganya sebelum tiap run live.
- **Batas biaya** — Saldo prabayar dan spend limit per key. Pemakaian dapat melewati limit paling banyak sebesar satu permintaan. Jika saldo kurang, gateway mengecilkan `max_tokens`, sehingga jawaban dapat terpotong dengan `finish_reason` `length`.
- **Pengiriman ulang** — Gateway mengulang ke model yang sama sebelum jawaban dimulai dan tidak menagih dua kali. Kirim `Idempotency-Key` dari attempt_id. Matikan retry di sisi klien.
- **Timeout klien** — Model tetap menyelesaikan jawaban dan ditagih. Tahan reservasi, lalu rekonsiliasi lewat `/v1/generation`.
- **Sinyal blokir** — `content_blocked` dan `content_policy_violation` pada HTTP 400 dipetakan ke `filtered`. Error 5xx tidak ditagih.
- **Data** — Model ZDR dilayani penyedia berkontrak tanpa penyimpanan. Model `:eco` dan semua model GPT memakai kapasitas gabungan pihak ketiga tanpa ZDR. Pakai data sintetis.
- **Belum pasti** — Asal kapasitas gabungan tidak dapat diverifikasi, jadi jangan menyimpulkan mutu model resmi dari hasilnya. Cara mematikan reasoning berasal dari dokumentasi pembuat model dan perlu diuji lewat CosmosIn.

## Urutan pekerjaan

- [ ] **03.1** Daftarkan provider, model_id, versi tarif, tanggal verifikasi, batas token dan kebijakan data. Gunakan key proyek terpisah dari environment gateway. Nonaktifkan retry SDK dan perpindahan model otomatis.
- [ ] **03.2** Buat mode fixture, replay dan live yang harus dipilih eksplisit. Mock respons valid, JSON rusak, HTTP 429 dan timeout. Simpan metadata yang disanitasi, penggunaan aktual dan alasan singkat keputusan.
- [ ] **03.3** Gabungkan pemicu per agent per hari. Saat tenggat nyata terlewati, pakai rencana valid atau fallback. Rekonsiliasi respons terlambat tanpa menerapkan tindakan kedaluwarsa.
- [ ] **03.4** Setelah pemilik menetapkan cap dan mengaktifkan live, batasi uji awal pada $0,05 atau lima panggilan, mana lebih dulu. Sisihkan biaya dari budget global. Cocokkan data provider sebelum melanjutkan.
- [ ] **03.5** Peta sinyal resmi tiap adapter ke outcome sebelum membaca JSON. Rekam versi pemetaan dan uji daftar fixture safeguard sebelum mengaktifkan live.

## Uji penerimaan

- [ ] **T03.1** Tanpa kredensial, harga pasti, atau cap aktif → tidak ada pengiriman. Replay tetap berjalan tanpa kunci.
- [ ] **T03.2** Respons berisi perintah tambahan atau nilai negatif → ditolak, fallback tercatat, biaya tetap diselesaikan.
- [ ] **T03.3** Putar ulang keputusan valid dari checkpoint → transaksi sama dan jumlah tagihan tetap. Pastikan log tidak mengandung secret.
- [ ] **T03.4** [Safeguard](../SAFEGUARDS.md) · HTTP 200 berisi penolakan, streaming terfilter, 429 dan timeout → outcome terpisah. Tidak ada aksi dari keluaran terblokir, pengiriman ulang, atau perpindahan provider.

## Bukti selesai

Laporkan dua status terpisah, adapter lulus mock dan verifikasi live. Selama live belum diaktifkan, lanjutkan pengembangan offline dan jangan menyatakan biaya provider telah tervalidasi.

**Berikutnya** — [04 · Eksperimen pertama · Harga sebuah rencana](04-eksperimen.md)
