# 13 · GOD MODE · Ketahanan dan rilis

**The First Commit · v1.0**  
[Master plan](../MASTER_PLAN.md) · [Aturan MVP](../PLAN.md) · [← Fase 12](12-oracle.md)

## Target demo

**Dunia bertahan saat akses API dihentikan.** Jalankan eksperimen terkontrol yang dapat diulang dari checkpoint. Ukur layanan yang masih tersedia setelah keputusan generatif berhenti.

**Bekal dari fase 12** — Dari pengeluaran global sampai satu tindakan warga.

## Aturan implementasi

Setiap intervensi memiliki ID, pembuat, cabang sasaran, hari efektif, durasi, perubahan yang dizinkan dan kondisi berhenti. Uji destruktif dijalankan pada cabang terisolasi. Hanya pemilik dapat mengubah batas finansial secara terpisah dari eksperimen.

## Urutan pekerjaan

- [x] **13.1** Bekukan manifest dan buat satu kontrol per perlakuan. Jalankan tiga skenario utama di bawah. Ukur 30 hari dasar, 30 hari perlakuan dan 30 hari pemulihan jika berlaku.
- [x] **13.2** Energy Crisis mengurangi jatah baru 80%. The Great Silence menutup pengiriman berbayar selama 30 hari simulasi. The Death of the Sun menutupnya hingga akhir eksperimen, termasuk historian, evaluator, embedding dan tugas latar.
- [x] **13.3** Uji tambahan satu variabel per cabang, misalnya perubahan harga virtual, kehilangan akses sebagian memori, model baru atau kebangkitan arsip. Jangan mengubah data induk.
- [x] **13.4** Ukur kebutuhan terpenuhi per warga, kegagalan kontrak, umur rencana, antrean dan konsumsi energi. Catat hari pertama layanan turun di bawah 80% dari kontrol selama tiga hari berturut-turut. Jika kontrol nol, pakai selisih absolut.
- [x] **13.5** Siapkan rilis satu host dengan proses terpisah untuk engine dan gateway, backup konsisten, rotasi log, versi migrasi, secret di luar repo, alarm biaya dan prosedur restore. Uji beban 10, 100, 1.000 agent dengan fixture sebelum menaikkan populasi live.

## Uji penerimaan

- [x] **T13.1** Stop-paid saat ada request aktif → tidak ada kiriman baru. Rekonsiliasi tagihan lama masih berjalan. Aktivasi kembali tidak membanjiri provider dengan antrean usang.
- [x] **T13.2** Restore setelah crash → verifikasi ledger dan reservasi terlebih dahulu. Selama status belum jelas, jalankan mode offline saja.
- [x] **T13.3** Pada skenario permanen, seluruh inferensi baru nol. Laporkan layanan yang tetap berfungsi lewat aturan, termasuk kapan rencana habis. Jangan menganggap waktu yang maju sebagai bukti keberhasilan.
- [x] **T13.4** [Safeguard](../SAFEGUARDS.md) · Selama eksperimen tanpa API, keputusan terblokir tidak dapat diaktifkan ulang oleh operator melalui replay otomatis, historian, antrean latar atau pemulihan layanan.

## Bukti selesai

Terbitkan manifest, rekaman tersanitasi, laporan eksperimen berpasangan, panduan start/stop/restore dan daftar keterbatasan. Tandai rilis siap live hanya jika rekonsiliasi provider, pembatasan biaya, pemulihan dan kill switch sudah diuji.

## Catatan pelaksanaan

- **Status** — Lulus uji offline tanpa panggilan berbayar. Dikerjakan sebelum fase 12 atas keputusan pemilik. Versi 1.0 belum ditandai karena dashboard ditunda dan sebagian pengaman belum dicoba dengan CosmosIn sungguhan. Lihat [kesiapan live](../OPERATIONS.md#kesiapan-live).
- **Eksperimen** — [Hasil lima seed](../../experiments/ketahanan-20261224T221058-fixture/decision.md) untuk dua kota, satu kontrol dan enam perlakuan. Setiap dunia hidup 30 hari, lalu dicabangkan untuk 30 hari perlakuan dan 30 hari pemulihan.
- **Kota pasar** — AI menyusun rencana, pasar dan rencana cadangan memakai aturan. Tiga puluh hari tanpa AI tidak mengubah skor. Bila AI padam selamanya, kota ini jatuh pada krisis air berikutnya, hari 76 sampai 80, lalu pulih karena pasokan kembali. Dugaan bahwa kota ini tidak pernah jatuh tidak terpenuhi.
- **Penyebabnya** — Saat AI padam, lima rumah pembeli air menyimpan 25 unit. Cadangan itu habis pada krisis pertama dan tinggal sekitar 1 unit pada hari 70, sedangkan kontrol sudah kembali ke 25. Aturan cadangan hanya membeli untuk hari itu, tidak mengisi ulang stok.
- **Kota bicara** — Barang hanya berpindah lewat permintaan yang dipahami AI. Kota ini jatuh pada hari 36, enam hari setelah kiriman berhenti, dan tidak satu pun rumah tercukupi pada 30 hari terakhir bila padam permanen. Setelah hening berakhir, layanan pulih pada hari 63.
- **Dipotong atau dihentikan** — Jatah turun 80% jauh lebih ringan daripada berhenti total: median 231 dibanding 50 dari 300. Biaya berpikir tiga kali lipat hampir seburuk berhenti, median 87, dan tidak pulih selama harganya tetap.
- **Yang tidak berpengaruh** — Kehilangan separuh ingatan bahasa dan mengganti AI contoh hampir tidak mengubah skor.
- **Rencana terakhir** — Setelah padam, rencana buatan AI terakhir dipakai pada hari 36. Pasar dan pencatatan tetap jalan. Jasa konsultan dan bahasa berhenti total. Kiriman baru nol di sepuluh dunia.
- **Intervensi** — Punya ID, pembuat, hari mulai, lama dan kondisi berhenti. Hanya bisa dijalankan di cabang, tidak memuat batas uang, dan perbedaan aturan terhadap kontrol diperiksa hanya satu.
- **Keputusan tertutup** — Tetap tertutup selama padam, setelah pulih, saat dicabangkan ulang dan saat dipulihkan dari arsip. Uji ini menemukan satu bug pada replay yang sudah diperbaiki.
- **Operasi** — [Panduan](../OPERATIONS.md) memuat cara mulai, berhenti, backup, pemulihan dan daftar keterbatasan. Gateway bisa berjalan di proses terpisah yang memegang key dan ledger. Bila proses itu mati, dunia lanjut dengan aturan.
- **Uji beban** — Waktu naik sebanding dengan populasi, sekitar 7 detik per hari simulasi untuk 1.000 warga. Dengan anggaran tetap, bagi rata ke 100 warga membuat tidak seorang pun sempat berpikir.
- **Kalibrasi** — Lama krisis air dan jatah harian dipilih memakai seed 47 dan 48. Kalibrasi itu sudah menunjukkan hipotesis pertama akan gagal. Hipotesisnya sengaja tidak diubah.
- **Batas saat ini** — AI di sini kebijakan contoh, dan kedua kota sengaja dibuat berlawanan. Kebangkitan arsip sudah diuji di [fase 08](08-genesis.md), tidak diulang di sini. Historian LLM dan embedding belum ada, jadi yang diuji adalah semua jenis kiriman yang ada sekarang.

**Tinjauan akhir** — [Kembali ke pertanyaan riset dan batas rilis](../MASTER_PLAN.md).
