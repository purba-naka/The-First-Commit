# 05 · CORTEX · Promosi dan penurunan model

**The First Commit · v0.2**  
[Master plan](../MASTER_PLAN.md) · [Aturan MVP](../PLAN.md) · [← Fase 04](04-eksperimen.md) · [Fase 06 →](06-trust.md)

## Target demo

**Hak model mengikuti bukti per jenis pekerjaan.** Uji apakah biaya tambahan model premium sepadan untuk negosiasi atau perencanaan krisis. Hindari satu peringkat global untuk semua pekerjaan.

**Bekal dari fase 04** — Biaya dan kualitas tiga strategi dapat dibandingkan.

## Aturan implementasi

Simpan default_tier, authorized_tier per kategori dan active_model per keputusan. T0 menjalankan aturan. T1–T5 memetakan model API berdasarkan hasil benchmark. T6 adalah gabungan beberapa model yang masing-masing perlu reservasi. Jika model baru atau tarif berubah, tandai bukti terkait untuk evaluasi ulang.

## Urutan pekerjaan

- [ ] **05.1** Mulai dengan dua model. Definisikan standar minimum tiap tugas, misalnya validitas rencana, jumlah kebutuhan terpenuhi selama tujuh hari dan stok terburuk. Pilih metode termurah yang memenuhi standar.
- [ ] **05.2** Klasifikasikan kegagalan data, instruksi, tool, provider dan kapabilitas. Hanya dugaan keterbatasan model yang memicu trial. Sisihkan sampel acak dari tugas sukses untuk mengurangi bias.
- [ ] **05.3** Uji awal 20 pasangan observasi identik dalam salinan dunia dengan strategi lawan tetap. Bayar kedua percobaan dari riset. Ukur selisih kualitas dan biaya termasuk kegagalan. Gunakan sampel baru untuk konfirmasi.
- [ ] **05.4** Tetapkan ambang sebelum uji. Contoh promosi terbatas lima keputusan jika kandidat memenuhi target minimal 90% dan unggul minimal 10 poin persentase dalam pilot dan konfirmasi, tanpa melewati cap. Jika bukti meragukan, tetap di tier asal.
- [ ] **05.5** Turunkan default jika model murah memenuhi standar dan tertinggal maksimal 2 poin persentase pada dua jendela berturut-turut. Tunggu satu jendela sebelum perubahan berikutnya. Bedakan pembatasan saat krisis dari penurunan permanen.

## Uji penerimaan

- [ ] **T05.1** Agent sengaja gagal atau sangat kaya → tak ada promosi tanpa bukti independen. Izin riset tidak berlaku untuk obrolan.
- [ ] **T05.2** Dua keluaran shadow diuji → hanya aksi produksi yang memengaruhi pasar. Tanpa jatah riset, trial ditunda.
- [ ] **T05.3** Gangguan layanan terkonfirmasi sebelum kirim → alternatif yang diizinkan dengan biaya terbatas atau aturan tetap. Jika status ambigu, hentikan eskalasi.
- [ ] **T05.4** [Safeguard](../SAFEGUARDS.md) · Penolakan atau filter → tutup aksi, batalkan trial terkait yang belum dikirim, tandai pasangan tidak lengkap. Tidak ada promosi, demosi, delegasi atau ganti provider karena penolakan.

## Bukti selesai

Buat kartu kinerja per kategori, model, versi, biaya per sukses dan jumlah sampel. Tunjukkan satu jejak promosi dan satu demosi dengan fixture. Jangan jadikan ambang pilot sebagai klaim statistik.

**Berikutnya** — [06 · TRUST dan MARKET · Kontrak dan jasa kecerdasan](06-trust.md)
