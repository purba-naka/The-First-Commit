# 12 · ORACLE · Dashboard dan observasi

**The First Commit · v0.7**  
[Master plan](../MASTER_PLAN.md) · [Aturan MVP](../PLAN.md) · [← Fase 11](11-contact.md) · [Fase 13 →](13-god-mode.md)

**Status** — Ditunda atas keputusan pemilik, 24 Desember 2026. Fase 13 dikerjakan lebih dulu.

## Target demo

**Dari pengeluaran global sampai satu tindakan warga.** Pemilik bisa menjawab ke mana energi pergi, siapa yang gagal memperoleh air dan apakah dunia masih bergerak saat API dimatikan. Mulai dari data rekaman agar pengembangan UI gratis.

**Bekal dari fase 11** — Dua dunia dapat bertukar pesan tanpa berbagi akses sistem.

## Aturan implementasi

Gunakan FastAPI di depan view baca dari event log. Next.js atau UI web ringan menampilkan snapshot awal, lalu event sejak cursor terakhir. Proses observasi tidak memutuskan aksi warga. Pisahkan hak melihat data dari hak mengubah waktu dan pengeluaran.

## Urutan pekerjaan

- [ ] **12.1** Buat GET /worlds/{id}/summary, /events?after= dan /agents/{id} dalam konteks dunia terpilih. Kembalikan state_version, waktu dunia dan timestamp UTC. Gunakan SSE atau WebSocket untuk pembaruan.
- [ ] **12.2** Buat layar utama dengan waktu, energi tersedia, biaya final, dana tertahan, backlog, kebutuhan terpenuhi dan jumlah warga aktif/dorman. Bedakan angka fixture dari uang asli melalui label teks.
- [ ] **12.3** Hubungkan grafik krisis ke household_id, plan_id, decision_id dan attempt_id. Tampilkan model, alasan singkat, biaya, sumber ingatan dan hasil. Batasi akses informasi personal pada peran pemilik.
- [ ] **12.4** Tambahkan silsilah, jaringan kepercayaan, perubahan hukum dan perbandingan cabang. Muat ringkasan dahulu, detail secara bertahap. Sediakan tabel yang dapat dibaca tanpa grafik.
- [ ] **12.5** Tampilkan kontrol pause, resume, step, speed dan stop-paid hanya pada peran sah. Validasi server, audit perubahan, dan abaikan perintah ganda. Pisahkan pause dunia dari penutupan gateway.

## Uji penerimaan

- [ ] **T12.1** Koneksi putus lalu kembali → cursor mengejar event yang tertinggal tanpa menghitung dua kali. Jika cursor kedaluwarsa, ambil snapshot baru.
- [ ] **T12.2** Angka tagihan cocok dengan ledger global walau dunia berganti. Dashboard offline tidak memanggil model.
- [ ] **T12.3** Telusuri kekurangan air hari 12 ke rencana dan biaya. Jika keputusan berbasis aturan, tampilkan 0 Æ dan ID aturan.
- [ ] **T12.4** [Safeguard](../SAFEGUARDS.md) · Dashboard membedakan penolakan, filter, gangguan teknis dan biaya tertahan. Saat pengiriman nol, tampilkan N/A. Jangan tampilkan prompt mentah.

## Bukti selesai

Sediakan demo dari fixture untuk kondisi normal, krisis, budget habis dan layanan terputus. Sertakan tes otorisasi kontrol, navigasi keyboard, layar sempit dan tampilan label tanpa bergantung pada warna.

**Berikutnya** — [13 · GOD MODE · Ketahanan dan rilis](13-god-mode.md)
