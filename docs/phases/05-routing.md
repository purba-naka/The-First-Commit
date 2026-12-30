# 05 · CORTEX · Promosi dan penurunan model

**The First Commit · v0.2**  
[Master plan](../MASTER_PLAN.md) · [Aturan MVP](../PLAN.md) · [← Fase 04](04-eksperimen.md) · [Fase 06 →](06-trust.md)

## Target demo

**Hak model mengikuti bukti per jenis pekerjaan.** Uji apakah biaya tambahan model premium sepadan untuk negosiasi atau perencanaan krisis. Hindari satu peringkat global untuk semua pekerjaan.

**Bekal dari fase 04** — Biaya dan kualitas tiga strategi dapat dibandingkan.

## Aturan implementasi

Simpan default_tier, authorized_tier per kategori dan active_model per keputusan. T0 menjalankan aturan. T1–T5 memetakan model API berdasarkan hasil benchmark. T6 adalah gabungan beberapa model yang masing-masing perlu reservasi. Jika model baru atau tarif berubah, tandai bukti terkait untuk evaluasi ulang.

## Urutan pekerjaan

- [x] **05.1** Mulai dengan dua model. Definisikan standar minimum tiap tugas, misalnya validitas rencana, jumlah kebutuhan terpenuhi selama tujuh hari dan stok terburuk. Pilih metode termurah yang memenuhi standar.
- [x] **05.2** Klasifikasikan kegagalan data, instruksi, tool, provider dan kapabilitas. Hanya dugaan keterbatasan model yang memicu trial. Sisihkan sampel acak dari tugas sukses untuk mengurangi bias.
- [x] **05.3** Uji awal 20 pasangan observasi identik dalam salinan dunia dengan strategi lawan tetap. Bayar kedua percobaan dari riset. Ukur selisih kualitas dan biaya termasuk kegagalan. Gunakan sampel baru untuk konfirmasi.
- [x] **05.4** Tetapkan ambang sebelum uji. Contoh promosi terbatas lima keputusan jika kandidat memenuhi target minimal 90% dan unggul minimal 10 poin persentase dalam pilot dan konfirmasi, tanpa melewati cap. Jika bukti meragukan, tetap di tier asal.
- [x] **05.5** Turunkan default jika model murah memenuhi standar dan tertinggal maksimal 2 poin persentase pada dua jendela berturut-turut. Tunggu satu jendela sebelum perubahan berikutnya. Bedakan pembatasan saat krisis dari penurunan permanen.

## Uji penerimaan

- [x] **T05.1** Agent sengaja gagal atau sangat kaya → tak ada promosi tanpa bukti independen. Izin riset tidak berlaku untuk obrolan.
- [x] **T05.2** Dua keluaran shadow diuji → hanya aksi produksi yang memengaruhi pasar. Tanpa jatah riset, trial ditunda.
- [x] **T05.3** Gangguan layanan terkonfirmasi sebelum kirim → alternatif yang diizinkan dengan biaya terbatas atau aturan tetap. Jika status ambigu, hentikan eskalasi.
- [x] **T05.4** [Safeguard](../SAFEGUARDS.md) · Penolakan atau filter → tutup aksi, batalkan trial terkait yang belum dikirim, tandai pasangan tidak lengkap. Tidak ada promosi, demosi, delegasi atau ganti provider karena penolakan.

## Bukti selesai

Buat kartu kinerja per kategori, model, versi, biaya per sukses dan jumlah sampel. Tunjukkan satu jejak promosi dan satu demosi dengan fixture. Jangan jadikan ambang pilot sebagai klaim statistik.

## Catatan pelaksanaan

- **Status** — Mesin uji dan aturan hak lulus uji offline. Dua uji berbayar pada tugas krisis selesai 24 Desember 2026, masing-masing 40 pasang. Total 24.572 Æ, sama persis dengan penurunan saldo.
- **Hasil berbayar** — Dibanding model murah dengan prompt lama (78%), prompt baru mencapai 80% dan `deepseek-v4-pro` 82%. Keduanya di bawah target 90%, jadi hak tidak berubah. Biaya `deepseek-v4-pro` 577 Æ per keputusan, sekitar 19 kali model murah.
- **Pola kegagalan** — Enam dari tujuh kegagalan `deepseek-v4-pro` terjadi saat model memilih `keep_plan` dan mempertahankan tawaran lama. Dari 22 rencana barunya, hanya satu yang gagal. Dugaan berikutnya adalah ajakan mempertahankan rencana setelah gagal membeli, bukan tingkat model.
- **Standar minimum** — Keputusan berhasil bila rumah tangga terpenuhi minimal sebanyak kebijakan tanpa LLM terbaik pada situasi yang sama selama tujuh hari. Target mutlak tidak dipakai karena saat krisis kebijakan yang menawar tiga kali harga pun hanya memenuhi 75% kasus. Airnya tidak dijual.
- **Hak pertama dari bukti nyata** — Tugas rutin memakai aturan tetap. Aturan setara dengan `deepseek-v4.1-flash-1214` pada dua jendela berisi 20 pasang, tanpa biaya baru karena memakai keputusan yang sudah terekam. Tugas krisis tetap memakai model itu, 78% berbanding 75%. Hak yang berlaku ada di `routing/live.json`.
- **Ruang perbaikan** — Uji berbayar dibatalkan sebelum panggilan pertama bila pembanding sudah terlalu dekat dengan patokan. Tugas rutin tidak lolos syarat ini. Tugas krisis masih punya ruang sekitar 20 poin.
- **Pembagian kerja** — `first-commit trial` menulis kartu kinerja dan pasangan ke `trials/`. `run --mode live --use-routing` memakai hak yang berlaku. Hak lima keputusan pindah ke satu run dan dibatasi ledger, sehingga restart tidak mengisinya ulang.
- **Prompt** — `pasar-id-2` menghapus angka contoh yang ditiru model. Saat seluruh kota memakai prompt tanpa contoh, harga naik dan lebih banyak pembelian gagal. Lihat [uji jati diri](../../experiments/jati-20261224T191155-live/analysis.md). Versi prompt ikut dikunci di manifest dan dihitung sebagai kandidat tersendiri.
- **Identitas rekaman** — Sejak 25 Desember 2026 uji memeriksa setiap keputusan satu per satu: mode, sumber, model, prompt, tarif, konteks dan bukti pemrosesan. Yang tidak cocok atau tidak lengkap dikeluarkan dan alasannya ditulis di `excluded.json`, tanpa membeli jawaban pengganti.
- **Kesebandingan jendela** — Pilot dan konfirmasi, juga dua jendela demosi, harus sama mode, kategori, kandidat, pembanding, versi dan aturan evaluasinya. Bila versi berubah, hitungan demosi dimulai lagi.
- **Batas ukuran** — Uji menilai satu keputusan selama tujuh hari, sedangkan warga lain memakai rencana lama atau aturan tetap. Manfaat cadangan jangka panjang tidak terlihat. Kebijakan yang menang dengan menawar lebih tinggi sedikit mengurangi jatah kota, jadi periksa kolom hari kota di kartu.

**Berikutnya** — [06 · TRUST dan MARKET · Kontrak dan jasa kecerdasan](06-trust.md)
