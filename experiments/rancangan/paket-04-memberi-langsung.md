# Rencana Paket 04: memberi langsung antar-agent

Disusun 1 Januari 2027. **Masih rencana.** Arahnya menunggu pilihan pemilik, belum ada kode, dan belum ada izin menjalankan dunia berbayar.

## Pertanyaan

Bila agent bisa menyerahkan barang atau alat langsung kepada agent lain, apakah muncul hubungan yang bertahan, atau mereka tetap bekerja sendiri-sendiri?

Tidak ada yang memberi adalah hasil yang sah.

## Kenapa perlu

| Bukti dari dunia `luas-guna` | Luna, hari 1–58 | DeepSeek, hari 1–92 |
|---|---:|---:|
| Pesan terkirim | 0 | 1 |
| Hari-pasangan berada di lokasi yang sama | 433 | 474 |
| Salah satunya kurang tepat satu bahan untuk sebuah alat, dan temannya membawanya | 274 (63%) | 251 (53%) |
| Satu bertas penuh, satunya punya ruang | 181 | 229 |
| Barang ditaruh, lalu jenis yang sama diambil agent lain di tempat itu dalam 3 hari | 17 dari 64 | 47 dari 163 |

Kesempatannya banyak. Angka 63% dan 53% adalah batas atas, karena agent mungkin belum mengenal resepnya. Pengambilan sesudah penaruhan juga tidak membuktikan niat memberi.

Dua hal yang menghalangi sekarang:
1. Tidak ada tindakan memberi. Menaruh di tanah bisa diambil siapa saja.
2. **Agent tidak bisa melihat apa yang dibawa temannya.** Mereka hanya melihat siapa yang hadir. Jadi kebutuhan dan kelebihan orang lain tidak pernah tampak.

## Rujukan

| Sumber | Temuan yang relevan | Batasnya bagi kita |
|---|---|---|
| [Artificial Leviathan, 2024/2026](https://arxiv.org/abs/2406.14373) | Agent punya tindakan menyumbang, berdagang, bertani dan merampok. Pada percobaan dasarnya tidak satu pun agent pernah menyumbang. Dagang terjadi, dan naik setelah keadaan aman | Agentnya diberi watak mementingkan diri, dan ada kelangkaan pangan |
| [GovSim, NeurIPS 2024](https://arxiv.org/abs/2404.16698) | Tanpa komunikasi, agent memakai sumber daya bersama 22% lebih boros. Kebanyakan model gagal menjaga sumber daya itu | Ada sesi diskusi bersama yang diwajibkan |
| [Peterson, 1993](https://anthrosource.onlinelibrary.wiley.com/doi/10.1525/aa.1993.95.4.02a00050) | Pada masyarakat pemburu-peramu, banyak berbagi terjadi karena **diminta**, bukan karena ditawari | Tentang manusia. [Altman, 2011](https://doi.org/10.22459/epak.03.2011.13) menilai kadarnya belum terukur |

Pelajarannya: menyediakan tombol memberi saja kemungkinan besar tidak cukup. Kebutuhan orang lain harus terlihat, dan meminta harus semudah memberi.

## Pilihan arah

| Arah | Aturan yang ditambahkan | Yang ingin dilihat |
|---|---|---|
| A. Berbagi | `give` dan `ask` | Siapa menolong siapa, apakah dibalas, dan apakah pasangan bertahan |
| B. Tukar-menukar | `offer` dan `accept`: dua barang berpindah bersamaan atau tidak sama sekali | Nilai tukar, langganan, dan pedagang |
| C. Kerja bersama | bangunan yang butuh bahan dari beberapa agent, misalnya jembatan yang menggantikan jalur air | Apakah mereka menggalang bahan tanpa disuruh |
| D. Mengelola milik bersama | barang tumbuh lebih lambat bila diambil sampai habis | Apakah muncul kesepakatan menjaga |

Satu arah per dunia. Yang lain bisa menyusul.

## Aturan dasar bila arah A dipilih

| Tindakan | Akibat |
|---|---|
| `give` (`target_id`, `item`) | Satu unit barang atau satu alat pindah ke tas penerima pada hari itu |
| `ask` (`target_id`, `item`) | Penerima melihat permintaan itu besok pagi. Tidak ada kewajiban, dan tidak ada hukuman bila diabaikan |

- Hanya kepada agent yang hadir di lokasi yang sama.
- `give` gagal bila penerima sudah pergi, tidur, atau tasnya penuh. Barang tetap di pemberi.
- Umur alat tidak berubah saat berpindah tangan.
- Kedua pihak melihat faktanya di riwayat: "menerima 1 kayu dari a05". Tidak ada nilai, skor, atau pujian.
- Permintaan tersimpan sampai dilihat sekali, seperti pesan.
- `give` boleh menjadi langkah rencana. Bila gagal, rencana berhenti seperti langkah lain.

## Yang terlihat

Pada `present`, setiap agent yang hadir ditambah alat yang dibawanya, dan mungkin isi tasnya. Ini memengaruhi hasil, jadi ditanyakan ke pemilik.

## Yang tidak ditambahkan

- Misi menolong, hadiah, reputasi, skor pertemanan, dan persona.
- Lapar, haus, atau hukuman bagi yang tidak berbagi.
- Pemberitahuan resep. Resep tetap hanya menyebar lewat pesan dan tanda.

## Ukuran, ditetapkan sebelum dunia dimulai

Pembanding: dunia DeepSeek `luas-guna`, hari yang sama, seed 47.

- Jumlah pemberian dan permintaan, serta bagian permintaan yang dipenuhi dalam 5 hari.
- Pemberian yang dibalas pasangan yang sama, dan berapa lama jaraknya.
- Pemberian yang berguna: barangnya dipakai penerima dalam 10 hari.
- Pesan, dan berapa yang memuat kebutuhan, lokasi atau resep. Dibaca manual.
- Apakah satu agent menjadi pemberi tetap, seperti a10 di dunia Luna kedua.
- Jawaban sah, biaya per keputusan, dan ukuran permintaan.

Bila tidak ada pemberian sampai hari 40, dunia tetap diteruskan dan dilaporkan apa adanya.

## Jebakan

1. Dunia `natural-1` sampai `natural-9` harus tetap terulang identik. Tindakan baru hanya untuk aturan baru.
2. Pemberian dan pengambilan pada hari yang sama harus tetap menjaga jumlah barang, juga bila dua agent memberi ke satu penerima yang ruangnya tinggal satu.
3. Tas penerima yang berubah pada hari yang sama bisa menggagalkan rencananya. Itu wajar, tetapi alasannya harus jelas.
4. Melihat isi tas teman bisa membocorkan nama barang yang belum dikenal. Itu disengaja, tetapi tes kebocoran harus disesuaikan.
5. Permintaan bisa menjadi cara baru berbasa-basi. Hitung terpisah dari pesan.

## Urutan kerja

1. Pemilik memilih arah.
2. Rancangan rinci, lalu tes pengunci perilaku lama.
3. Aturan, prompt, pengamat, dan tampilan pemantau: panah pemberian di peta.
4. Dunia acak, uji kerusakan, dan regresi penuh.
5. Laporan akhir dunia DeepSeek yang sekarang, sebagai pembanding.
6. Dunia baru, setelah pilot dinilai resmi.

Perkiraan biaya: seperti dunia sekarang, US$0,15–0,30, paling tinggi US$1,05 dengan batas 3 juta token.
