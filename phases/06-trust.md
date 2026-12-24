# 06 · TRUST dan MARKET · Kontrak dan jasa kecerdasan

**The First Commit · v0.3a**  
[Master plan](../MASTER_PLAN.md) · [Aturan MVP](../PLAN.md) · [← Fase 05](05-routing.md) · [Fase 07 →](07-akasha.md)

## Target demo

**Agent bisa menyewa jasa dan menilai mitra.** Bisakah agent hemat menyewa peneliti mahal untuk satu keputusan daripada selalu memakai model premium? Mulai dari satu jenis kontrak dengan hasil yang dapat diperiksa.

**Bekal dari fase 05** — Hak model mengikuti bukti per jenis pekerjaan.

## Aturan implementasi

Pemberi kerja mengunci ₡. Konsultan memakai alokasi Æ miliknya melalui gateway. Verifikator menguji rencana terhadap snapshot yang disepakati. Uang berpindah setelah hasil lolos. Hak menggunakan model dan kunci provider tidak ikut berpindah.

## Urutan pekerjaan

- [ ] **06.1** Buat Contract dengan pihak, tenggat simulasi, syarat sukses, nilai escrow, hash snapshot dan status. Terapkan alur tawar → terima → kirim → verifikasi → bayar atau refund.
- [ ] **06.2** Implementasikan skor kompetensi, ketepatan waktu dan integritas per kategori dari bukti kontrak. Estimasi awal keberhasilan (sukses + 1) / (kontrak terverifikasi + 2). Tampilkan n agar satu transaksi tidak terlihat meyakinkan.
- [ ] **06.3** Pisahkan kepercayaan pribadi dari rekam publik. Batasi pengaruh transaksi berulang dari pasangan yang sama. Gangguan provider tidak otomatis dianggap tidak jujur.
- [ ] **06.4** Bandingkan keputusan mandiri, sewa jasa, dan tawaran termurah pada kebutuhan identik. Catat biaya komunikasi dan keberhasilan akhir pada pengguna jasa.

## Uji penerimaan

- [ ] **T06.1** Kontrak kedaluwarsa saat agent tidur → escrow kembali tepat sekali. Duplikasi hasil tidak menggandakan pembayaran.
- [ ] **T06.2** Janji tanpa bukti atau pesan pujian berulang → tidak mengubah skor publik. Agent baru tetap bisa ikut tender kecil.
- [ ] **T06.3** Jumlah saldo bebas ditambah escrow tetap sama. Kredit yang berpindah tidak membuat Æ baru.
- [ ] **T06.4** [Safeguard](../SAFEGUARDS.md) · Konsultan menerima penolakan provider → tidak ada penalti reputasi atau pengalihan permintaan ke konsultan lain. Terapkan aturan pengembalian escrow sesuai kontrak.

## Bukti selesai

Tampilkan riwayat satu tender, bukti verifikasi dan alasan pemilihan. Sertakan grafik hubungan berarah yang menunjukkan dua pihak dapat memberi tingkat kepercayaan berbeda pada konsultan yang sama.

**Berikutnya** — [07 · AKASHA · Memori dan teknologi bersama](07-akasha.md)
