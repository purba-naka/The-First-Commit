# 10 · CHRONICLE · Sejarah dan percabangan

**The First Commit · v0.6a**  
[Master plan](../MASTER_PLAN.md) · [Aturan MVP](../PLAN.md) · [← Fase 09](09-senate.md) · [Fase 11 →](11-contact.md)

## Target demo

**Satu keadaan awal menghasilkan dua eksperimen yang dapat diaudit.** Uji proposal yang sama dalam dua sejarah alternatif. Contohnya, satu dunia membagikan jatah merata, dunia lain membiayai beasiswa penemu.

**Bekal dari fase 09** — Masyarakat dapat mengubah distribusi energi secara terbatas.

## Aturan implementasi

Event log adalah catatan primer. Git menyimpan snapshot tersanitasi, teks hukum, katalog teknologi dan ringkasan era di repo sejarah khusus. Setiap manifest memuat world_id, parent_id, fork_event_id, versi skema, seed, model, aturan dan checksum. Tagihan nyata berada di luar riwayat tersebut.

## Urutan pekerjaan

- [ ] **10.1** Ekspor pada perubahan hukum, peristiwa besar, dan checkpoint berkala. Terapkan daftar berkas yang boleh ditulis. Hindari commit per tick, secret, data provider mentah atau memori privat.
- [ ] **10.2** Bangun pemutar ulang dari snapshot dan event berikutnya. Migrasikan versi skema secara eksplisit. Tandai arsip tidak cocok jika checksum berbeda.
- [ ] **10.3** Buat fork dari akhir hari sebelum voting. Salin state virtual sebagai kondisi awal. Hak live pada fork berawal nol. Transfer jatah baru dari pool global tanpa menyalin reservasi induk.
- [ ] **10.4** Bedakan replay, yang memakai keputusan rekaman, dari rerun, yang dapat menghasilkan pilihan dan tagihan baru. Larang merge otomatis saldo atau kontrak. Impor artefak hanya lewat validasi normal.
- [ ] **10.5** Sediakan narasi sejarah dari event terpilih. Ringkasan LLM opsional memerlukan jatah dan referensi ID event untuk tiap klaim.

## Uji penerimaan

- [ ] **T10.1** Restore dunia sebelum tagihan → angka pengeluaran global tetap. Fork tanpa alokasi → hanya mode offline.
- [ ] **T10.2** Rekaman tanpa satu event penting → replay berhenti dan menyebut ID. Jangan mengisi celah dengan API baru.
- [ ] **T10.3** Ubah satu aturan di B → A tetap identik dengan kontrol. Perbedaan snapshot tidak memuat kredensial.
- [ ] **T10.4** [Safeguard](../SAFEGUARDS.md) · Fork dan restore mempertahankan penanda aksi tertutup tanpa menyalin konten sensitif. Fork tidak dapat mengirim ulang permintaan yang ditolak.

## Bukti selesai

Hasilkan dua manifest bertaut, diff aturan, laporan selisih skor, dan demonstrasi pemulihan offline dari salinan bersih.

**Berikutnya** — [11 · First Contact · Bahasa dan kontak lintas dunia](11-contact.md)
