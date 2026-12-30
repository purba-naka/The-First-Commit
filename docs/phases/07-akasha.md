# 07 · AKASHA · Memori dan teknologi bersama

**The First Commit · v0.3b**  
[Master plan](../MASTER_PLAN.md) · [Aturan MVP](../PLAN.md) · [← Fase 06](06-trust.md) · [Fase 08 →](08-genesis.md)

## Target demo

**Satu penemuan dapat digunakan ulang dan diuji nilainya.** Ubah keputusan berulang menjadi keahlian yang menghemat energi. Invensi pertama yang layak dicoba adalah aturan stok untuk menghadapi gangguan pasokan.

**Bekal dari fase 06** — Agent bisa menyewa jasa dan menilai mitra.

## Aturan implementasi

Pisahkan memori pribadi, fakta publik, dan katalog skill. Setiap entri membawa asal event, pemilik, cakupan akses, versi dunia, prasyarat, masa berlaku dan hasil verifikasi. Ambil informasi relevan via indeks teks sebelum mempertimbangkan embedding API berbayar.

## Urutan pekerjaan

- [x] **07.1** Tambahkan catatan pengalaman ringkas dan retrieval dengan batas token. Tampilkan ID sumber bila sebuah ingatan memengaruhi keputusan.
- [x] **07.2** Terima proposal aturan deklaratif dengan operator terbatas, misalnya jika stok air kurang dari dua, beli maksimal dua. Batasi jumlah langkah. Jangan mengeksekusi Python kiriman agent.
- [x] **07.3** Uji pada skenario yang tidak dipakai saat penemuan. Publikasikan hanya jika tidak menurunkan standar kualitas. Versikan perubahan dan dukung penonaktifan cepat.
- [x] **07.4** Hitung penghematan bersih = biaya pembanding untuk beban sama − biaya aktual − riset − validasi − pemeliharaan. Royalti ₡ berasal dari pengguna. Hadiah Æ hanya berupa realokasi sah.
- [x] **07.5** Lacak transmisi budaya melalui rantai cerita privat. Bandingkan isi setiap versi dengan event asli, sambil membedakan cerita dari fakta yang bisa digunakan sistem.

## Uji penerimaan

- [x] **T07.1** Harga atau hukum berubah → tolak cache lama jika prasyarat gugur. Memori pribadi tidak muncul di prompt pengguna lain.
- [x] **T07.2** Skill menghemat 1.000 Æ tetapi riset memakai 1.200 Æ → hasil bersih −200 Æ. Jangan menghitung penghematan dua kali.
- [x] **T07.3** Putuskan akses ke pembuat skill → pengguna berlisensi tetap dapat menjalankan versi sah sesuai isi kontrak.
- [x] **T07.4** [Safeguard](../SAFEGUARDS.md) · Keluaran terblokir tidak muncul di indeks memori, cache, katalog skill, data warisan atau prompt berikutnya.

## Bukti selesai

Buat katalog versi, laporan biaya amortisasi dan replay sebelum/sesudah. Pertahankan penggunaan API untuk keputusan baru ketika skill tidak berlaku. Tidak ada model lokal.

## Catatan pelaksanaan

- **Status** — Lulus uji offline. Usulan skill dan ingatan belum pernah diuji dengan LLM sungguhan.
- **Penemuan pertama** — [`cadangan_air@2`](../../akasha/cadangan_air-v2/value.md) mengisi gudang saat pasokan normal dan membeli secukupnya saat krisis. Median skornya 297 pada `ketat` dan 292 pada `geser`. Aturan tetap memperoleh 285 dan 284, sedangkan LLM kelompok C 284 dan 282. Skill tidak memakai panggilan LLM.
- **Versi yang ditolak** — `cadangan_air@1` menimbun terus saat krisis. Ketika hanya separuh warga memakainya, rumah terburuk di satu dunia uji turun dari 26 menjadi 25 hari. Versi 2 diuji pada seed baru dan skenario baru, `pasar_fajar_paceklik`, yang kekurangannya pangan.
- **Syarat terbit** — Skor kota dan rumah terburuk tidak boleh turun di satu pun dunia uji, baik saat semua warga maupun separuh warga memakainya. Tiap versi memakai seed uji sendiri.
- **Asal penemuan** — Aturan ini ditulis tangan. Agent belum menemukannya sendiri. Jalur usulan (`parse_proposal`) sudah menolak kode, operator asing dan jawaban yang diblokir.
- **Penghematan** — Terhadap C hasil bersihnya 29.542 Æ untuk 10 dunia. Bila seluruh biaya eksperimen pembanding dibebankan, skill baru impas setelah 32 dunia.
- **Ingatan** — Catatan ditulis engine dari kejadian, bukan dari teks model. Prompt `pasar-id-3` dapat memuatnya. Bawaannya tetap `pasar-id-2` sampai manfaatnya diukur.
- **Cerita** — [Contoh rantai](../../akasha/contoh-cerita.md) menunjukkan perubahan isi per generasi terhadap rekaman asli. Perubahan itu acak dari engine. Cerita tidak pernah dipakai sebagai fakta.
- **Penonaktifan** — `first-commit skill disable` mencegah run baru memakai skill. Penghentian di tengah run memakai `skill_shutdown` pada konfigurasi. Lisensi yang sudah dibeli tetap berlaku bila penemunya pergi.

**Berikutnya** — [08 · GENESIS · Keturunan, usia dan hibernasi](08-genesis.md)
