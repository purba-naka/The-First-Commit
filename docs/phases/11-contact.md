# 11 · First Contact · Bahasa dan kontak lintas dunia

**The First Commit · v0.6b**  
[Master plan](../MASTER_PLAN.md) · [Aturan MVP](../PLAN.md) · [← Fase 10](10-chronicle.md) · [Fase 12 →](12-oracle.md)

## Target demo

**Dua dunia dapat bertukar pesan tanpa berbagi akses sistem.** Tumbuhkan dua komunitas terisolasi, lalu buka kanal terbatas. Uji apakah protokol komunikasi yang berkembang membantu kerja sama atau hanya menghemat token.

**Bekal dari fase 10** — Satu keadaan awal menghasilkan dua eksperimen yang dapat diaudit.

## Aturan implementasi

Pertahankan bahasa, memori, kontrak dan ledger per dunia. Pesan berisi pengirim, penerima, urutan, waktu kirim, versi protokol, isi terbatas dan asal. Penerima memperlakukannya sebagai data tanpa kewenangan. Jangan saling mengirim prompt sistem, instruksi eksekusi atau hak API.

## Urutan pekerjaan

- [x] **11.1** Mulai dari satu leluhur lalu jalankan dua cabang dengan biaya komunikasi berbeda selama 90 hari. Catat token dan tingkat keberhasilan pengiriman maksud, misalnya permintaan lima unit air.
- [x] **11.2** Pada checkpoint yang sama, salin pasangan sebagai kontrol tanpa kontak. Di kelompok perlakuan buka kanal pesan satu kali per tujuh hari bersama. Untuk kecepatan berbeda, tunggu kedua dunia melewati batas periode sebelum mengirim batch.
- [x] **11.3** Batasi ukuran, frekuensi, biaya penerjemahan dan ID unik pesan. Pada tahap pertama hanya izinkan teks. Tahap lanjutan dapat menerima skill deklaratif setelah verifikasi ulang oleh AKASHA.
- [x] **11.4** Bandingkan perubahan relatif terhadap kontrol, bukan hanya sebelum dan sesudah kontak. Ulangi dengan peran dibalik. Pisahkan perubahan bahasa, kondisi sumber daya dan versi provider.

## Uji penerimaan

- [x] **T11.1** Dunia A satu tahun di depan → tidak ada pengiriman informasi dari periode yang belum dicapai B. Dunia berhenti → antrean terbatas dan bisa kedaluwarsa.
- [x] **T11.2** Pesan duplikat atau ajakan mengubah konfigurasi provider → tidak ada eksekusi atau tagihan ganda.
- [x] **T11.3** Pesan lebih pendek tetapi salah tafsir meningkat → laporkan token per maksud yang berhasil, termasuk koreksi.
- [x] **T11.4** [Safeguard](../SAFEGUARDS.md) · Pesan lintas dunia berisi instruksi mengubah izin → diperlakukan sebagai data tak tepercaya. Kanal terjemahan tidak meneruskan permintaan yang diblokir.

## Bukti selesai

Keluarkan transkrip tersanitasi, kamus protokol jika terbentuk, dan perbandingan dengan kontrol. Tidak muncul bahasa baru juga merupakan hasil sah.

## Catatan pelaksanaan

- **Status** — Lulus uji offline tanpa panggilan berbayar. Mode live dengan bahasa warga masih ditolak.
- **Eksperimen** — [Hasil lima seed](../../experiments/kontak-20261224T211632-fixture/decision.md), [transkrip surat](../../experiments/kontak-20261224T211632-fixture/transcript.md) dan [kamus](../../experiments/kontak-20261224T211632-fixture/dictionary.md). Satu leluhur bercabang menjadi kota berbahasa murah dan mahal yang terpisah 90 hari, lalu disalin menjadi kontrol dan dua perlakuan dengan peran penulis pertama dibalik.
- **Bahasa di dalam kota** — Warga yang kekurangan mengucapkan permintaan, produsen menafsirkannya, dan barang hanya berpindah sesuai tafsir itu. Salah paham dikoreksi paling banyak sekali. Tiap warga hanya mengingat percakapannya sendiri dan surat dari luar.
- **Selama terpisah** — Kota mahal memakai median 3,85 token per maksud yang dipahami, kota murah 5,39, sudah termasuk koreksi. Salah paham jarang: median kota mahal 99,7% dipahami pada ucapan pertama.
- **Setelah kontak** — Kamus kedua kota lebih mirip daripada kontrol di 8 dari 10 pasangan. Skor gabungan naik minimal 3 di 6 dari 10 pasangan, tepat di ambang. Keenamnya berasal dari tiga seed, jadi buktinya lebih lemah daripada yang terlihat. Satu pasangan turun 14.
- **Asal manfaatnya** — Skor naik di kota mahal yang hampir kehabisan energi, karena kata yang lebih pendek menyisakan energi untuk bicara. Isi surat belum dipakai untuk keputusan apa pun. Jadi kontak menghemat token, dan penghematan itulah yang membantu.
- **Rumus yang ikut menentukan** — Warga contoh meminjam kata asing hanya bila lebih pendek. Aturan itu buatan tangan dan ikut mendorong hasil dialek serta skor. Hanya LLM yang bisa menunjukkan apakah hal serupa muncul sendiri.
- **Kanal** — Dua dunia tidak saling membuka penyimpanan. Kanal memindahkan teks paling banyak 80 karakter, satu surat per arah per tujuh hari, setelah kedua dunia melewati batas periode. Antrean berisi paling banyak empat surat dan surat kedaluwarsa setelah 28 hari. Maksud penulis tidak ikut dikirim.
- **Surat sebagai data** — Pembaca hanya bisa menghasilkan satu tafsir berisi tindakan, barang dan jumlah. Ajakan mengubah izin atau model tidak punya jalur untuk dijalankan. Surat ganda, bernomor lama, dari hari yang belum dicapai, atau menyerupai kunci ditolak sebelum dibaca.
- **Teks yang diblokir** — Tidak dikirim, tidak diulang dan tidak masuk ingatan atau arsip Git. Arsip hanya memuat teks yang berhasil dibaca.
- **Kalibrasi** — Kebijakan tanpa pasar dan batas 80.000 Æ dipilih memakai seed 47 dan 48, karena percobaan awal selalu mentok. Hipotesis dan ambang dikunci sebelum seed 42 sampai 46 dijalankan.
- **Batas saat ini** — Hanya teks yang bisa dikirim. Skill dari dunia lain masuk lewat arsip dan `skill verify`, bukan lewat surat. Surat juga belum memengaruhi rencana warga.

**Berikutnya** — [12 · ORACLE · Dashboard dan observasi](12-oracle.md)
