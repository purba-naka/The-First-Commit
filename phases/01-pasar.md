# 01 · MARKET · Krisis di Pasar Fajar

**The First Commit · v0.1 · PR 02**  
[Master plan](../MASTER_PLAN.md) · [Aturan MVP](../PLAN.md) · [← Fase 00](00-chronos.md) · [Fase 02 →](02-aether.md)

## Target demo

**Sepuluh rumah tangga menghadapi kekurangan air.** Buat lingkungan yang hasilnya dapat dihitung tanpa meminta opini LLM. Pertanyaan uji adalah siapa yang kekurangan air dan keputusan mana yang menyebabkannya.

**Bekal dari fase 00** — Dunia bisa berhenti, dilanjutkan, dan diputar ulang.

## Aturan implementasi

Lima produsen pangan dan lima produsen air masing-masing mulai dengan 2 pangan, 2 air, 100 ₡. Produksi normal 3 unit barang spesialis per hari. Air turun menjadi 1 per produsen pada hari 11–15, pulih hari 16. Konsumsi maksimal satu unit tiap jenis per rumah per hari. Satu poin jika keduanya terpenuhi. Tidak ada kelahiran atau kematian selama eksperimen.

## Urutan pekerjaan

- [ ] **01.1** Tulis scenarios/pasar_fajar.json. Sembunyikan jadwal krisis dari observasi. Bekukan harga terakhir, stok pribadi dan pengumuman publik sebelum keputusan.
- [ ] **01.2** Implementasikan set_plan sesuai PLAN.md untuk 1–7 hari. Bandingkan kebijakan simpan satu, jual maksimal dua dan beli satu seharga 1 ₡ dengan fixture penimbun cadangan.
- [ ] **01.3** Pasangkan penjual termurah dengan pembeli tertinggi pada harga penjual. Acak seri dengan seed harian. Batasi kuantitas menurut stok, permintaan dan saldo. Larang jual beli dengan diri sendiri.
- [ ] **01.4** Laporkan stok awal + produksi + pembelian − penjualan − konsumsi per barang setiap hari. Hubungkan kekurangan ke rencana dan trade_id. Bedakan aksi terencana dan fallback.

## Uji penerimaan

- [ ] **T01.1** Hari 10, 11, 15, 16 → produksi air total 15, 5, 5, 15. Jangan memaksa kelangkaan jika stok lama cukup.
- [ ] **T01.2** Total uang selalu 1.000 ₡, stok tidak negatif dan transaksi gagal tidak memindahkan apa pun. Skor maksimum 300.
- [ ] **T01.3** Ubah urutan kedatangan keputusan tanpa mengubah isi → hasil pasar sama. Periksa satu transaksi dengan hitungan manual.
- [ ] **T01.4** [Safeguard](../SAFEGUARDS.md) · Satu agent menerima respons terfilter → abaikan seluruh order dari respons itu. Hanya rencana independen yang sah boleh dipakai. Pasar warga lain tetap berjalan.

## Bukti selesai

Sertakan report.json dan satu catatan kasus rumah tangga yang dapat ditelusuri ke harga, stok, serta konsumsi. Jalankan ulang tanpa API dari hari 10.

**Berikutnya** — [02 · AETHER · Buku biaya dan hak energi](02-aether.md)
