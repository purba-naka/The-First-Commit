# 01 · MARKET · Krisis di Pasar Fajar

**The First Commit · v0.1 · PR 02**  
[Master plan](../MASTER_PLAN.md) · [Aturan MVP](../PLAN.md) · [← Fase 00](00-chronos.md) · [Fase 02 →](02-aether.md)

## Target demo

**Sepuluh rumah tangga menghadapi kekurangan air.** Buat lingkungan yang hasilnya dapat dihitung tanpa meminta opini LLM. Pertanyaan uji adalah siapa yang kekurangan air dan keputusan mana yang menyebabkannya.

**Bekal dari fase 00** — Dunia bisa berhenti, dilanjutkan, dan diputar ulang.

## Aturan implementasi

Lima produsen pangan dan lima produsen air masing-masing mulai dengan 2 pangan, 2 air, 100 ₡. Produksi normal 3 unit barang spesialis per hari. Air turun menjadi 1 per produsen pada hari 11–15, pulih hari 16. Konsumsi maksimal satu unit tiap jenis per rumah per hari. Satu poin jika keduanya terpenuhi. Tidak ada kelahiran atau kematian selama eksperimen.

## Urutan pekerjaan

- [x] **01.1** Tulis scenarios/pasar_fajar.json. Sembunyikan jadwal krisis dari observasi. Bekukan harga terakhir, stok pribadi dan pengumuman publik sebelum keputusan.
- [x] **01.2** Implementasikan set_plan sesuai PLAN.md untuk 1–7 hari. Bandingkan kebijakan simpan satu, jual maksimal dua dan beli satu seharga 1 ₡ dengan fixture penimbun cadangan.
- [x] **01.3** Pasangkan penjual termurah dengan pembeli tertinggi pada harga penjual. Acak seri dengan seed harian. Batasi kuantitas menurut stok, permintaan dan saldo. Larang jual beli dengan diri sendiri.
- [x] **01.4** Laporkan stok awal + produksi + pembelian − penjualan − konsumsi per barang setiap hari. Hubungkan kekurangan ke rencana dan trade_id. Bedakan aksi terencana dan fallback.

## Uji penerimaan

- [x] **T01.1** Hari 10, 11, 15, 16 → produksi air total 15, 5, 5, 15. Jangan memaksa kelangkaan jika stok lama cukup.
- [x] **T01.2** Total uang selalu 1.000 ₡, stok tidak negatif dan transaksi gagal tidak memindahkan apa pun. Skor maksimum 300.
- [x] **T01.3** Ubah urutan kedatangan keputusan tanpa mengubah isi → hasil pasar sama. Periksa satu transaksi dengan hitungan manual.
- [x] **T01.4** [Safeguard](../SAFEGUARDS.md) · Satu agent menerima respons terfilter → abaikan seluruh order dari respons itu. Hanya rencana independen yang sah boleh dipakai. Pasar warga lain tetap berjalan.

## Bukti selesai

Sertakan report.json dan satu catatan kasus rumah tangga yang dapat ditelusuri ke harga, stok, serta konsumsi. Jalankan ulang tanpa API dari hari 10.

## Catatan pelaksanaan

- **Temuan negatif** — Skenario asli tidak menimbulkan kekurangan. Stok air mencapai 70 unit pada akhir hari 10 dan masih 45 pada akhir hari 15. Kebijakan pembanding memperoleh 300/300 pada seed 42–46, sehingga tidak ada ruang perbaikan untuk diukur.
- **Keputusan pemilik** — Skenario asli dipertahankan sebagai kontrol. `pasar_fajar_ketat` menambahkan batas simpan 5 unit per barang dan krisis hari 11–20. Pada seed 42–46 pembanding memperoleh 285/300 dan penimbun cadangan 295–299/300. Fase 04 perlu memakai keduanya.
- **Tafsir aturan** — `trade_failed` hanya berarti pesanan beli tidak terisi penuh. Penawaran jual yang tidak laku terjadi hampir setiap hari karena pasokan normal melebihi permintaan. Pasar pangan diproses sebelum pasar air. `sell.keep` bersifat opsional dengan nilai bawaan 1.
- **Batas saat ini** — Reputasi mitra masih kosong sampai fase 06. Keputusan tertunda selalu 0 sampai ada antrean live pada PR 04.
- **Contoh kasus** — `first-commit run --scenario pasar_fajar_ketat --fixtures contoh_krisis`, lalu `first-commit report --agent Bima --day 16`. Bima kekurangan air karena tidak ada penawaran tersisa. Pesanan Nova sebanyak 3 air per hari membuang sebagian stok di atas batas simpan dan menurunkan skor kota dari 285 menjadi 280.

**Berikutnya** — [02 · AETHER · Buku biaya dan hak energi](02-aether.md)
