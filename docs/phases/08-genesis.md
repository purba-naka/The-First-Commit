# 08 · GENESIS · Keturunan, usia dan hibernasi

**The First Commit · v0.4**  
[Master plan](../MASTER_PLAN.md) · [Aturan MVP](../PLAN.md) · [← Fase 07](07-akasha.md) · [Fase 09 →](09-senate.md)

## Target demo

**Strategi diwariskan tanpa menyalin hak premium.** Amati apakah penghematan, kesabaran atau kerja sama diwariskan dan membantu bertahan di bawah kelangkaan. Pisahkan evolusi kebijakan dari perubahan model provider.

**Bekal dari fase 07** — Satu penemuan dapat digunakan ulang dan diuji nilainya.

## Aturan implementasi

Pisahkan identitas, kepribadian, tujuan, memori, kecenderungan memilih tool, horizon rencana, usia kalender dan jumlah keputusan kognitif. Rentang sifat 0–1. Gunakan rata-rata kedua orang tua ditambah mutasi kecil terikat rentang. Usulan awal peluang mutasi per sifat 5%. Catat seed dan nilai sebelum serta sesudah.

## Urutan pekerjaan

- [x] **08.1** Buat state active, conservative, instinctive, dormant dan archived. Hibernasi menunda inference. Transaksi dan kewajiban yang sudah dijadwalkan tetap diproses.
- [x] **08.2** Terapkan kelahiran atomik dengan transfer stok, ₡ dan hak Æ yang memang tersedia dari orang tua. Beri ID baru dan akses awal berdasarkan kebijakan dunia. Ikat batas populasi pada konfigurasi eksperimen.
- [x] **08.3** Tambahkan warisan skill berizin dan pesan terakhir. Selesaikan utang sesuai aturan sebelum pembagian harta. Rekonstruksi dari arsip membuat identitas baru dengan referensi asal.
- [x] **08.4** Uji tiga kelompok dengan seed berpasangan, tanpa mutasi, mutasi aktif, dan sifat acak tanpa warisan. Pertahankan versi provider dan anggaran. Bandingkan keberhasilan keturunan pada jumlah rumah tangga aktif yang setara.

- [x] **08.5** Tambahkan jati diri, yaitu teks pendek yang ditulis warga sendiri tentang tujuan dan gayanya. Prompt terdiri dari bagian terkunci (aturan dunia, format, batas keamanan) dan bagian jati diri. Batasi panjang serta frekuensi revisi, simpan setiap versi, dan izinkan keturunan mewarisi, mengubah atau menolaknya. Bandingkan dengan kelompok tanpa jati diri pada seed dan anggaran yang sama.

## Uji penerimaan

- [x] **T08.1** Orang tua tidak mampu membiayai kelahiran → tidak ada transfer parsial. Reputasi atau kuota premium tidak diturunkan.
- [x] **T08.2** Hari ke-1.000 membangunkan agent tepat sekali. Habisnya saldo tidak mengarsipkan seluruh populasi.
- [x] **T08.3** Dua agent lahir bersama, satu tidur panjang → usia kalender sama namun jumlah keputusan berbeda.
- [x] **T08.4** [Safeguard](../SAFEGUARDS.md) · Penolakan provider tidak dihitung sebagai kegagalan kemampuan yang diwariskan. Keturunan tidak dapat melanjutkan permintaan yang diblokir.

- [x] **T08.5** Jati diri yang meminta perubahan aturan, anggaran atau format → bagian terkunci tidak berubah dan aksi tetap divalidasi engine. Teks yang diblokir provider tidak masuk ke versi berikutnya atau warisan.

## Bukti selesai

Ekspor pohon keluarga, distribusi sifat dan kelangsungan garis keturunan. Ukur kebutuhan terpenuhi per rumah tangga per hari, sertakan dorman agar mematikan aktivitas tidak menaikkan skor semu.

## Catatan pelaksanaan

- **Status** — Lulus uji offline. Jati diri sudah diuji dengan LLM. Kelahiran dan pewarisan belum.
- **Jati diri live** — [Analisis](../../experiments/jati-20261224T191155-live/analysis.md) lima dunia. Nasib warga tidak berubah secara konsisten, tetapi mereka menyisakan lebih banyak barang sendiri di semua dunia. Ukuran keragaman rencana mentok dan harus diganti sebelum dipakai lagi.
- **Eksperimen warisan** — [Hasil lima seed](../../experiments/silsilah-20261224T185901-fixture/decision.md) selama 260 hari, sampai 13 generasi. Saat krisis, warisan dengan mutasi unggul atas sifat acak di tiga seed dan kalah di dua seed. Ini belum cukup untuk menyatakan warisan lebih baik.
- **Seleksi** — Sifat hemat naik dari 0,47 menjadi sekitar 0,67 pada kelompok yang mewariskan, di semua seed. Sifat netral `ingin_tahu` juga ikut naik 0,04 sampai 0,09 karena kebetulan. Pergeseran hemat jauh lebih besar, jadi seleksi mungkin terjadi, tetapi belum terbukti.
- **Kota runtuh** — Pada seed 46, kelompok warisan dan mutasi menyusut sampai satu orang, sedangkan kelompok acak bertahan. Pendirinya paling boros dari seed yang diperiksa, sehingga sedikit yang mampu membiayai kelahiran. Mutasi 5% terlalu jarang untuk menyelamatkannya.
- **Titik keputusan kedua** — Penghematan terbawa ke keturunan dan kebutuhan tetap dihitung per rumah per hari. Tidak ada warga yang ditidurkan dalam eksperimen ini, jadi hasilnya bukan akibat aktivitas yang dimatikan.
- **Aturan kelahiran** — Kelahiran memindahkan stok, Credits dan hak Æ dari dua orang tua dalam satu event. Bila salah satu tidak mampu, tidak ada yang berpindah. Ledger mengikuti event itu dan aman diulang setelah restart.
- **Jati diri** — Teks paling banyak 200 karakter, ditinjau paling cepat tiap 30 hari. Prompt `pasar-id-4` menaruhnya di bagian data, sehingga bagian aturan identik untuk semua warga. Teks yang diblokir tidak disimpan dan tidak diwariskan.
- **Batas saat ini** — Usia, kelahiran dan sifat hanya aktif lewat `--genesis`. Fungsi sifat ke rencana dibuat tangan. Dunia dengan konsultan dan kelahiran sekaligus baru diuji secara terbatas.

**Berikutnya** — [09 · SENATE · Organisasi dan pemerintahan](09-senate.md)
