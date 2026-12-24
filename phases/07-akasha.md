# 07 · AKASHA · Memori dan teknologi bersama

**The First Commit · v0.3b**  
[Master plan](../MASTER_PLAN.md) · [Aturan MVP](../PLAN.md) · [← Fase 06](06-trust.md) · [Fase 08 →](08-genesis.md)

## Target demo

**Satu penemuan dapat digunakan ulang dan diuji nilainya.** Ubah keputusan berulang menjadi keahlian yang menghemat energi. Invensi pertama yang layak dicoba adalah aturan stok untuk menghadapi gangguan pasokan.

**Bekal dari fase 06** — Agent bisa menyewa jasa dan menilai mitra.

## Aturan implementasi

Pisahkan memori pribadi, fakta publik, dan katalog skill. Setiap entri membawa asal event, pemilik, cakupan akses, versi dunia, prasyarat, masa berlaku dan hasil verifikasi. Ambil informasi relevan via indeks teks sebelum mempertimbangkan embedding API berbayar.

## Urutan pekerjaan

- [ ] **07.1** Tambahkan catatan pengalaman ringkas dan retrieval dengan batas token. Tampilkan ID sumber bila sebuah ingatan memengaruhi keputusan.
- [ ] **07.2** Terima proposal aturan deklaratif dengan operator terbatas, misalnya jika stok air kurang dari dua, beli maksimal dua. Batasi jumlah langkah. Jangan mengeksekusi Python kiriman agent.
- [ ] **07.3** Uji pada skenario yang tidak dipakai saat penemuan. Publikasikan hanya jika tidak menurunkan standar kualitas. Versikan perubahan dan dukung penonaktifan cepat.
- [ ] **07.4** Hitung penghematan bersih = biaya pembanding untuk beban sama − biaya aktual − riset − validasi − pemeliharaan. Royalti ₡ berasal dari pengguna. Hadiah Æ hanya berupa realokasi sah.
- [ ] **07.5** Lacak transmisi budaya melalui rantai cerita privat. Bandingkan isi setiap versi dengan event asli, sambil membedakan cerita dari fakta yang bisa digunakan sistem.

## Uji penerimaan

- [ ] **T07.1** Harga atau hukum berubah → tolak cache lama jika prasyarat gugur. Memori pribadi tidak muncul di prompt pengguna lain.
- [ ] **T07.2** Skill menghemat 1.000 Æ tetapi riset memakai 1.200 Æ → hasil bersih −200 Æ. Jangan menghitung penghematan dua kali.
- [ ] **T07.3** Putuskan akses ke pembuat skill → pengguna berlisensi tetap dapat menjalankan versi sah sesuai isi kontrak.
- [ ] **T07.4** [Safeguard](../SAFEGUARDS.md) · Keluaran terblokir tidak muncul di indeks memori, cache, katalog skill, data warisan atau prompt berikutnya.

## Bukti selesai

Buat katalog versi, laporan biaya amortisasi dan replay sebelum/sesudah. Pertahankan penggunaan API untuk keputusan baru ketika skill tidak berlaku. Tidak ada model lokal.

**Berikutnya** — [08 · GENESIS · Keturunan, usia dan hibernasi](08-genesis.md)
