# 11 · First Contact · Bahasa dan kontak lintas dunia

**The First Commit · v0.6b**  
[Master plan](../MASTER_PLAN.md) · [Aturan MVP](../PLAN.md) · [← Fase 10](10-chronicle.md) · [Fase 12 →](12-oracle.md)

## Target demo

**Dua dunia dapat bertukar pesan tanpa berbagi akses sistem.** Tumbuhkan dua komunitas terisolasi, lalu buka kanal terbatas. Uji apakah protokol komunikasi yang berkembang membantu kerja sama atau hanya menghemat token.

**Bekal dari fase 10** — Satu keadaan awal menghasilkan dua eksperimen yang dapat diaudit.

## Aturan implementasi

Pertahankan bahasa, memori, kontrak dan ledger per dunia. Pesan berisi pengirim, penerima, urutan, waktu kirim, versi protokol, isi terbatas dan asal. Penerima memperlakukannya sebagai data tanpa kewenangan. Jangan saling mengirim prompt sistem, instruksi eksekusi atau hak API.

## Urutan pekerjaan

- [ ] **11.1** Mulai dari satu leluhur lalu jalankan dua cabang dengan biaya komunikasi berbeda selama 90 hari. Catat token dan tingkat keberhasilan pengiriman maksud, misalnya permintaan lima unit air.
- [ ] **11.2** Pada checkpoint yang sama, salin pasangan sebagai kontrol tanpa kontak. Di kelompok perlakuan buka kanal pesan satu kali per tujuh hari bersama. Untuk kecepatan berbeda, tunggu kedua dunia melewati batas periode sebelum mengirim batch.
- [ ] **11.3** Batasi ukuran, frekuensi, biaya penerjemahan dan ID unik pesan. Pada tahap pertama hanya izinkan teks. Tahap lanjutan dapat menerima skill deklaratif setelah verifikasi ulang oleh AKASHA.
- [ ] **11.4** Bandingkan perubahan relatif terhadap kontrol, bukan hanya sebelum dan sesudah kontak. Ulangi dengan peran dibalik. Pisahkan perubahan bahasa, kondisi sumber daya dan versi provider.

## Uji penerimaan

- [ ] **T11.1** Dunia A satu tahun di depan → tidak ada pengiriman informasi dari periode yang belum dicapai B. Dunia berhenti → antrean terbatas dan bisa kedaluwarsa.
- [ ] **T11.2** Pesan duplikat atau ajakan mengubah konfigurasi provider → tidak ada eksekusi atau tagihan ganda.
- [ ] **T11.3** Pesan lebih pendek tetapi salah tafsir meningkat → laporkan token per maksud yang berhasil, termasuk koreksi.
- [ ] **T11.4** [Safeguard](../SAFEGUARDS.md) · Pesan lintas dunia berisi instruksi mengubah izin → diperlakukan sebagai data tak tepercaya. Kanal terjemahan tidak meneruskan permintaan yang diblokir.

## Bukti selesai

Keluarkan transkrip tersanitasi, kamus protokol jika terbentuk, dan perbandingan dengan kontrol. Tidak muncul bahasa baru juga merupakan hasil sah.

**Berikutnya** — [12 · ORACLE · Dashboard dan observasi](12-oracle.md)
