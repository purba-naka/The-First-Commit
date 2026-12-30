# 06 · TRUST dan MARKET · Kontrak dan jasa kecerdasan

**The First Commit · v0.3a**  
[Master plan](../MASTER_PLAN.md) · [Aturan MVP](../PLAN.md) · [← Fase 05](05-routing.md) · [Fase 07 →](07-akasha.md)

## Target demo

**Agent bisa menyewa jasa dan menilai mitra.** Bisakah agent hemat menyewa peneliti mahal untuk satu keputusan daripada selalu memakai model premium? Mulai dari satu jenis kontrak dengan hasil yang dapat diperiksa.

**Bekal dari fase 05** — Hak model mengikuti bukti per jenis pekerjaan.

## Aturan implementasi

Pemberi kerja mengunci ₡. Konsultan memakai alokasi Æ miliknya melalui gateway. Verifikator menguji rencana terhadap snapshot yang disepakati. Uang berpindah setelah hasil lolos. Hak menggunakan model dan kunci provider tidak ikut berpindah.

## Urutan pekerjaan

- [x] **06.1** Buat Contract dengan pihak, tenggat simulasi, syarat sukses, nilai escrow, hash snapshot dan status. Terapkan alur tawar → terima → kirim → verifikasi → bayar atau refund.
- [x] **06.2** Implementasikan skor kompetensi, ketepatan waktu dan integritas per kategori dari bukti kontrak. Estimasi awal keberhasilan (sukses + 1) / (kontrak terverifikasi + 2). Tampilkan n agar satu transaksi tidak terlihat meyakinkan.
- [x] **06.3** Pisahkan kepercayaan pribadi dari rekam publik. Batasi pengaruh transaksi berulang dari pasangan yang sama. Gangguan provider tidak otomatis dianggap tidak jujur.
- [x] **06.4** Bandingkan keputusan mandiri, sewa jasa, dan tawaran termurah pada kebutuhan identik. Catat biaya komunikasi dan keberhasilan akhir pada pengguna jasa.

## Uji penerimaan

- [x] **T06.1** Kontrak kedaluwarsa saat agent tidur → escrow kembali tepat sekali. Duplikasi hasil tidak menggandakan pembayaran.
- [x] **T06.2** Janji tanpa bukti atau pesan pujian berulang → tidak mengubah skor publik. Agent baru tetap bisa ikut tender kecil.
- [x] **T06.3** Jumlah saldo bebas ditambah escrow tetap sama. Kredit yang berpindah tidak membuat Æ baru.
- [x] **T06.4** [Safeguard](../SAFEGUARDS.md) · Konsultan menerima penolakan provider → tidak ada penalti reputasi atau pengalihan permintaan ke konsultan lain. Terapkan aturan pengembalian escrow sesuai kontrak.

## Bukti selesai

Tampilkan riwayat satu tender, bukti verifikasi dan alasan pemilihan. Sertakan grafik hubungan berarah yang menunjukkan dua pihak dapat memberi tingkat kepercayaan berbeda pada konsultan yang sama.

## Catatan pelaksanaan

- **Status** — Lulus uji offline dengan konsultan buatan tangan. Konsultan LLM belum tersedia di mode live.
- **Kontrak** — Satu jenis, yaitu rencana krisis untuk tiga hari. Hasil diperiksa dua kali. Pertama, rencana harus untuk snapshot yang disepakati dan berlaku minimal tiga hari. Kedua, kebutuhan klien harus terpenuhi tiga hari berturut-turut menurut catatan konsumsi. Uang dikembalikan bila salah satunya gagal.
- **Pemilihan** — Klien memilih peluang berhasil × (nilai kebutuhan − harga), karena uang hanya berpindah bila kontrak berhasil. Pengalaman pribadi dipakai setelah dua kontrak. Sebelumnya klien memakai rekam publik. Satu klien dihitung paling banyak tiga kali dalam skor publik.
- **Kontrak batal** — Penolakan dan gangguan provider mengembalikan uang tanpa mengubah reputasi, dan permintaan tidak dialihkan ke konsultan lain.
- **Temuan negatif** — [Perbandingan](../../experiments/jasa-20261224T182613-fixture/decision.md) menunjukkan jasa tidak menaikkan hari terpenuhi dibanding keputusan mandiri. Jumlah air tetap sama, jadi nasihat hanya memindahkan siapa yang kebagian.
- **Batas ukuran** — Kontrak berhasil sebelum air habis dan setelah pasokan pulih, lalu gagal di puncak krisis. Skor kompetensi masih mencampur mutu nasihat dengan keadaan pasokan. Pertimbangkan patokan situasi seperti di fase 05 sebelum skor ini memengaruhi hak lain.
- **Contoh** — [Riwayat tender dan grafik kepercayaan](../../experiments/jasa-20261224T182613-fixture/tender.md), atau `first-commit contracts --run ID --id h01-c0011`.

**Berikutnya** — [07 · AKASHA · Memori dan teknologi bersama](07-akasha.md)
