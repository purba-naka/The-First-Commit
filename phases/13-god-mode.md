# 13 · GOD MODE · Ketahanan dan rilis

**The First Commit · v1.0**  
[Master plan](../MASTER_PLAN.md) · [Aturan MVP](../PLAN.md) · [← Fase 12](12-oracle.md)

## Target demo

**Dunia bertahan saat akses API dihentikan.** Jalankan eksperimen terkontrol yang dapat diulang dari checkpoint. Ukur layanan yang masih tersedia setelah keputusan generatif berhenti.

**Bekal dari fase 12** — Dari pengeluaran global sampai satu tindakan warga.

## Aturan implementasi

Setiap intervensi memiliki ID, pembuat, cabang sasaran, hari efektif, durasi, perubahan yang dizinkan dan kondisi berhenti. Uji destruktif dijalankan pada cabang terisolasi. Hanya pemilik dapat mengubah batas finansial secara terpisah dari eksperimen.

## Urutan pekerjaan

- [ ] **13.1** Bekukan manifest dan buat satu kontrol per perlakuan. Jalankan tiga skenario utama di bawah. Ukur 30 hari dasar, 30 hari perlakuan dan 30 hari pemulihan jika berlaku.
- [ ] **13.2** Energy Crisis mengurangi jatah baru 80%. The Great Silence menutup pengiriman berbayar selama 30 hari simulasi. The Death of the Sun menutupnya hingga akhir eksperimen, termasuk historian, evaluator, embedding dan tugas latar.
- [ ] **13.3** Uji tambahan satu variabel per cabang, misalnya perubahan harga virtual, kehilangan akses sebagian memori, model baru atau kebangkitan arsip. Jangan mengubah data induk.
- [ ] **13.4** Ukur kebutuhan terpenuhi per warga, kegagalan kontrak, umur rencana, antrean dan konsumsi energi. Catat hari pertama layanan turun di bawah 80% dari kontrol selama tiga hari berturut-turut. Jika kontrol nol, pakai selisih absolut.
- [ ] **13.5** Siapkan rilis satu host dengan proses terpisah untuk engine dan gateway, backup konsisten, rotasi log, versi migrasi, secret di luar repo, alarm biaya dan prosedur restore. Uji beban 10, 100, 1.000 agent dengan fixture sebelum menaikkan populasi live.

## Uji penerimaan

- [ ] **T13.1** Stop-paid saat ada request aktif → tidak ada kiriman baru. Rekonsiliasi tagihan lama masih berjalan. Aktivasi kembali tidak membanjiri provider dengan antrean usang.
- [ ] **T13.2** Restore setelah crash → verifikasi ledger dan reservasi terlebih dahulu. Selama status belum jelas, jalankan mode offline saja.
- [ ] **T13.3** Pada skenario permanen, seluruh inferensi baru nol. Laporkan layanan yang tetap berfungsi lewat aturan, termasuk kapan rencana habis. Jangan menganggap waktu yang maju sebagai bukti keberhasilan.
- [ ] **T13.4** [Safeguard](../SAFEGUARDS.md) · Selama eksperimen tanpa API, keputusan terblokir tidak dapat diaktifkan ulang oleh operator melalui replay otomatis, historian, antrean latar atau pemulihan layanan.

## Bukti selesai

Terbitkan manifest, rekaman tersanitasi, laporan eksperimen berpasangan, panduan start/stop/restore dan daftar keterbatasan. Tandai rilis siap live hanya jika rekonsiliasi provider, pembatasan biaya, pemulihan dan kill switch sudah diuji.

**Tinjauan akhir** — [Kembali ke pertanyaan riset dan batas rilis](../MASTER_PLAN.md).
