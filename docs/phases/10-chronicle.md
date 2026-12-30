# 10 · CHRONICLE · Sejarah dan percabangan

**The First Commit · v0.6a**  
[Master plan](../MASTER_PLAN.md) · [Aturan MVP](../PLAN.md) · [← Fase 09](09-senate.md) · [Fase 11 →](11-contact.md)

## Target demo

**Satu keadaan awal menghasilkan dua eksperimen yang dapat diaudit.** Uji proposal yang sama dalam dua sejarah alternatif. Contohnya, satu dunia membagikan jatah merata, dunia lain membiayai beasiswa penemu.

**Bekal dari fase 09** — Masyarakat dapat mengubah distribusi energi secara terbatas.

## Aturan implementasi

Event log adalah catatan primer. Git menyimpan snapshot tersanitasi, teks hukum, katalog teknologi dan ringkasan era di repo sejarah khusus. Setiap manifest memuat world_id, parent_id, fork_event_id, versi skema, seed, model, aturan dan checksum. Tagihan nyata berada di luar riwayat tersebut.

## Urutan pekerjaan

- [x] **10.1** Ekspor pada perubahan hukum, peristiwa besar, dan checkpoint berkala. Terapkan daftar berkas yang boleh ditulis. Hindari commit per tick, secret, data provider mentah atau memori privat.
- [x] **10.2** Bangun pemutar ulang dari snapshot dan event berikutnya. Migrasikan versi skema secara eksplisit. Tandai arsip tidak cocok jika checksum berbeda.
- [x] **10.3** Buat fork dari akhir hari sebelum voting. Salin state virtual sebagai kondisi awal. Hak live pada fork berawal nol. Transfer jatah baru dari pool global tanpa menyalin reservasi induk.
- [x] **10.4** Bedakan replay, yang memakai keputusan rekaman, dari rerun, yang dapat menghasilkan pilihan dan tagihan baru. Larang merge otomatis saldo atau kontrak. Impor artefak hanya lewat validasi normal.
- [x] **10.5** Sediakan narasi sejarah dari event terpilih. Ringkasan LLM opsional memerlukan jatah dan referensi ID event untuk tiap klaim.

## Uji penerimaan

- [x] **T10.1** Restore dunia sebelum tagihan → angka pengeluaran global tetap. Fork tanpa alokasi → hanya mode offline.
- [x] **T10.2** Rekaman tanpa satu event penting → replay berhenti dan menyebut ID. Jangan mengisi celah dengan API baru.
- [x] **T10.3** Ubah satu aturan di B → A tetap identik dengan kontrol. Perbedaan snapshot tidak memuat kredensial.
- [x] **T10.4** [Safeguard](../SAFEGUARDS.md) · Fork dan restore mempertahankan penanda aksi tertutup tanpa menyalin konten sensitif. Fork tidak dapat mengirim ulang permintaan yang ditolak.

## Bukti selesai

Hasilkan dua manifest bertaut, diff aturan, laporan selisih skor, dan demonstrasi pemulihan offline dari salinan bersih.

## Catatan pelaksanaan

- **Status** — Lulus uji offline. Cabang live sudah diuji dengan server tiruan, belum dengan CosmosIn. Tidak ada panggilan berbayar di fase ini, dan ledger biaya nyata tidak berubah.
- **Eksperimen** — [Empat cabang dari masa lalu yang sama](../../experiments/cabang-20261224T204149-fixture/decision.md) pada dua skenario dan lima seed. [Dua sejarah](../../experiments/cabang-20261224T204149-fixture/two-histories.md) memuat dua manifest bertaut, aturan yang berbeda dan selisih skor.
- **Kendali** — Cabang tanpa perubahan mengulang induknya persis, event demi event, di 10 dari 10 dunia.
- **Kuorum** — Menurunkan kuorum dari 60% ke 30% menambah hukum hanya di 3 dari 10 dunia. Dugaan 60% dunia tidak terpenuhi. Skor kebutuhan dan rumah terburuk sama di semua dunia. Di satu dunia hukum tambahan memberi warga lebih banyak kesempatan berpikir, dari 4 menjadi 7 keputusan berbayar.
- **Beasiswa** — Lebih merata daripada bagi rata di 6 dari 10 dunia, tepat di ambang. Tiga dunia seri dan satu lebih buruk. Skor kebutuhan keduanya sama di semua dunia.
- **Pemulihan** — Arsip disalin tanpa folder `.git`, dibaca ulang, lalu dilanjutkan offline. Dua dunia yang dicoba menghasilkan event yang sama persis dengan rekaman asli.
- **Replay dan cabang** — `replay` membaca keputusan rekaman dan tidak membuat dunia baru. `fork` membuat dunia baru dan mengambil ulang semua keputusan setelah titik cabang. Bawaannya offline. `--mode live` meminta alokasi baru dari ledger dan bisa ditagih.
- **Yang boleh diubah** — Panjang dunia, kebijakan, strategi, serta cara, kuorum dan iuran pemerintahan. Seed, jumlah Æ dan mode ditolak. Perubahan kuorum menaikkan versi konstitusi.
- **Aksi tertutup** — Penanda disalin ke cabang dan diperbarui saat cabang dibuka lagi, jadi penolakan yang baru terjadi di induk setelah titik cabang juga berlaku. Penolakan di cabang tidak diteruskan ke induk.
- **Arsip** — Satu commit per peristiwa besar atau tiap 10 hari di repo terpisah, bawaannya `chronicle/`, yang diabaikan repo ini. Program hanya menulis berkas di daftar izin dan menolak folder yang bukan repo sejarah. Biaya nyata, ID tagihan, ingatan pribadi, pesan perpisahan dan teks jati diri disaring.
- **Akibat penyaringan** — Dunia yang memakai ingatan atau jati diri kehilangan teks itu saat dipulihkan dari arsip. Manifest menandainya sebagai dunia baru, bukan salinan utuh.
- **Skema** — Skema naik ke versi 2. Rekaman lama dimigrasikan eksplisit saat dicabangkan atau diarsipkan. Keadaan dibangun ulang dari event log, karena checkpoint lama belum memuat hitungan yang ditambahkan pada fase 08 dan 09. Sebanyak 116 rekaman lama masih cocok saat replay.
- **Batas saat ini** — Narasi disusun oleh aturan tetap dan setiap kalimat merujuk ID event. Ringkasan LLM belum disambungkan, tetapi pemeriksa rujukannya sudah ada. Cabang live belum tersedia untuk dunia dengan kelahiran atau pemerintahan.

**Berikutnya** — [11 · First Contact · Bahasa dan kontak lintas dunia](11-contact.md)
