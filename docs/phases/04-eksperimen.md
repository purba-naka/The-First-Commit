# 04 · Eksperimen pertama · Harga sebuah rencana

**The First Commit · v0.1 · PR 05**  
[Master plan](../MASTER_PLAN.md) · [Aturan MVP](../PLAN.md) · [← Fase 03](03-api.md) · [Fase 05 →](05-routing.md)

## Target demo

**Biaya dan kualitas tiga strategi dapat dibandingkan.** Cari tahu apakah keputusan multi-hari memberi hasil lebih baik untuk jatah energi yang sama. Pisahkan keberhasilan software dari keberhasilan hipotesis.

**Bekal dari fase 03** — Satu keputusan provider bisa ditelusuri tanpa tagihan replay.

## Aturan implementasi

A menggunakan aturan tetap. B meminta keputusan setiap hari selama saldo cukup. C mempertahankan rencana sampai tujuh hari dan meninjau saat pasokan berubah atau transaksi gagal. Gunakan peluang, observasi, model, dan fallback yang sama untuk B dan C. Jangan membocorkan tanggal krisis.

## Urutan pekerjaan

- [x] **04.1** Buat manifest untuk seed 42–46. Pisahkan RNG pasar dari RNG agen. Simpan versi prompt dan model. Pakai jadwal alokasi per skenario yang sama dan batasi total seluruh eksperimen di gateway.
- [x] **04.2** Jalankan offline sebelum live. Uji tambahan dengan waktu krisis diubah dan tidak diumumkan sebelumnya. Acak urutan kelompok pada pengujian live.
- [x] **04.3** Catat skor dari 300, skor minimum per rumah, hari sampai semua rumah pulih, biaya aktual, jumlah panggilan, fraksi fallback, serta keputusan tertunda. Tandai jika tidak pulih sebelum hari 30.
- [x] **04.4** Bandingkan selisih per seed, median dan rentang. Biaya nol dilaporkan terpisah. Simpan laporan hasil negatif dan alasan jika kebijakan tetap lebih baik.

## Uji penerimaan

- [x] **T04.1** Biaya C turun minimal 25% dibanding B, penurunan skor maksimal 2 poin persentase atau 6 dari 300, dan rumah terburuk tidak memburuk → hipotesis awal didukung untuk sampel ini.
- [x] **T04.2** Jika B dan C menghabiskan cap yang sama, bandingkan kebutuhan terpenuhi pada biaya tetap. Jika B gratis, penghematan persentase tidak terdefinisi.
- [x] **T04.3** Banyak fallback dapat menyamarkan kegagalan model. Tampilkan kontribusi fallback serta status fixture atau live pada setiap baris.
- [x] **T04.4** [Safeguard](../SAFEGUARDS.md) · Dari 10 attempt terkirim, satu ditolak dan satu terfilter → laporkan 2/10, pisahkan blokir lokal dan fallback. Semua biaya aktual tetap masuk laporan.

## Bukti selesai

Terbitkan comparisons.csv dan decision.md berisi keputusan lanjut, perbaiki, atau pertahankan aturan. Lima seed hanya eksplorasi. Hasil yang tidak sesuai target tetap menyelesaikan fase bila eksperimen dapat diaudit.

## Catatan pelaksanaan

- **Hasil live** — [Keputusan otomatis](../../experiments/exp-20261224T155245-live/decision.md) dan [analisis](../../experiments/exp-20261224T155245-live/analysis.md). C menghemat 49–57% dibanding B, tetapi tidak ada kelompok LLM yang konsisten mengalahkan aturan tetap.
- **Temuan negatif** — Contoh angka di prompt `pasar-id-1` ditiru model. Hasil ini menguji prompt tersebut, bukan batas kemampuan model.
- **Keputusan** — Aturan tetap dipakai untuk aktivitas rutin. Jadwal C dipakai bila LLM dipanggil. Perbaiki prompt sebelum menguji model yang lebih mahal.
- **Skenario** — Live memakai `pasar_fajar_ketat` dan `pasar_fajar_geser` (krisis hari 6–15). Skenario asli hanya diuji offline karena aturan tetap sudah 300/300.
- **Anggaran** — Eksperimen memakai pool riset dengan batas sama untuk tiap run. Eksperimen yang terhenti dilanjutkan dengan `first-commit experiment --resume ID`.

**Berikutnya** — [05 · CORTEX · Promosi dan penurunan model](05-routing.md)
