# Hasil observasi pertama Natural selama 30 hari

Satu dunia: seed 46, 30 hari, 10 individu, `deepseek-v4.1-flash-1214`, aturan `natural-3`, prompt `alam-id-4`. [Rancangan](rancangan.md) dikunci di `1b50367` sebelum permintaan pertama. Kode, prompt dan aturan tidak diubah selama dunia berjalan. Dunia berjalan antara 25 dan 29 Desember 2026, dan beberapa kali berhenti di antara dua hari simulasi: karena laptop dimatikan, dan sekali karena CosmosIn tidak bisa dihubungi saat pengecekan tarif. Tidak ada hari yang terpotong.

**Hasilnya tidak memenuhi dua dari tiga syarat kelayakan.** Pola di bawah ini hanya bahan untuk hipotesis.

| Syarat | Hasil | Ambang | Status |
|---|---|---|---|
| Jawaban sah | 225 dari 255 permintaan yang dijawab, 88,2%. Hari 1–24: 205 dari 230, 89,1% | 90% | **Gagal** |
| Tertunda karena jatah individu | 35 dari 290 kesempatan, 12,1%. Semuanya pada hari 25–30 | 5% | **Gagal**. Hari 25–30 dibaca terpisah |
| Jejak, biaya, replay | 255 permintaan, 43.662 Æ. Setiap permintaan sama persis dengan catatan tagihan provider. Ledger bersih. Replay identik dari hari 0, 10, 20 dan 29 | Cocok | Lulus |

Kriteria penghentian tidak pernah terpenuhi. Tidak ada penolakan, filter, pembatasan laju atau gangguan provider selama permintaan berjalan.

## Kenapa gagal

**Teks terlalu panjang.** Dari 30 jawaban tidak sah, 27 karena teks melewati batas: 14 catatan lebih dari 320 karakter, 11 pesan lebih dari 240 karakter, dan 2 keduanya. Sisanya 3 jawaban berbentuk salah. Menaikkan batas pesan dari 160 ke 240 belum cukup. Catatan sekarang ikut terpotong. Ke-30 jawaban tidak sah itu tetap dibayar: 6.238 Æ, atau 14,3% dari seluruh biaya.

**Energi individu habis.** Mulai hari 25, permintaan individu ditolak dengan alasan `saldo_agent`. Pada hari 30, kesepuluh individu tertunda. Ada dua penyebab:

- Biaya per permintaan naik dari rata-rata 137 Æ (hari 1–10) ke 185 Æ (11–20) dan 199 Æ (21–30), karena catatan yang dikirim terus bertambah.
- Setiap permintaan menahan dana sebesar biaya terburuk, 501 sampai 799 Æ, kira-kira empat kali biaya sebenarnya. Individu dengan sisa 532 sampai 769 Æ tidak bisa lagi mengirim permintaan. Total 6.338 Æ, atau 12,7% dari jatah dunia, tertinggal tanpa bisa dipakai.

Perkiraan pada hari 13 bahwa energi cukup sampai hari 30 ternyata salah, karena dihitung dari biaya rata-rata tanpa memperhitungkan kenaikan biaya dan cadangan biaya terburuk.

## 1. Tindakan per sepuluh hari

Penyebutnya 100 hari-individu per blok. Hitungan memuat tindakan yang dijalankan, baik dari keputusan baru maupun langkah rencana.

| Hari | Tidak sah | Tertunda | take berhasil/gagal | drop berhasil/gagal | move | say | observe | set_plan | no_op | leave_mark |
|---|---:|---:|---|---|---:|---:|---:|---:|---:|---:|
| 1–10 | 6 | 0 | 24 / 6 | 4 / 15 | 16 | 15 | 6 | 7 | 1 | 0 |
| 11–20 | 13 | 0 | 3 / 5 | 0 / 26 | 31 | 11 | 3 | 4 | 4 | 0 |
| 21–30 | 10 | 34 | 4 / 1 | 0 / 9 | 20 | 13 | 5 | 2 | 1 | 1 |

Semua `drop` yang tidak berhasil terjadi karena lokasi penuh: 49 sudah penuh saat diamati, dan 1 konflik karena individu lain lebih dulu mengisi ruang yang tersisa. Semua `take` yang gagal terjadi karena bawaan penuh (12 kali).

| Individu | Tindakan | take | drop | move | say | Lainnya | Tidak sah | Tertunda |
|---|---:|---:|---:|---:|---:|---|---:|---:|
| a01 | 23 | 3 | 5 | 6 | 4 | observe 3, no_op 1, leave_mark 1 | 2 | 5 |
| a02 | 19 | 3 | 3 | 5 | 8 | | 5 | 6 |
| a03 | 27 | 5 | 4 | 5 | 1 | set_plan 7, observe 3, no_op 2 | 2 | 1 |
| a04 | 28 | 4 | 8 | 11 | 2 | no_op 2, observe 1 | 1 | 1 |
| a05 | 26 | 6 | 3 | 6 | 6 | set_plan 3, no_op 1, observe 1 | 2 | 2 |
| a06 | 22 | 2 | 2 | 3 | 12 | observe 3 | 3 | 5 |
| a07 | 23 | 4 | 8 | 9 | 2 | | 4 | 3 |
| a08 | 21 | 4 | 8 | 8 | 0 | set_plan 1 | 4 | 5 |
| a09 | 22 | 7 | 7 | 7 | 0 | set_plan 1 | 4 | 4 |
| a10 | 26 | 5 | 6 | 7 | 4 | observe 3, set_plan 1 | 2 | 2 |

**Dunia menjadi penuh.** Barang hanya habis lewat pindah dua langkah (water) dan tanda (fiber). Selama 30 hari terpakai 10 water dan 1 fiber, sedangkan lokasi tumbuh kembali 20 water dan 7 fiber. Mulai hari 7, setiap pagi kelima lokasi penuh saat diamati. Hanya pada pagi hari 2, 3, 4 dan 6 ada lokasi yang masih punya ruang. Ruang hanya sempat terbuka di tengah hari ketika ada yang mengambil barang lebih dulu, seperti pada hari 7 di l4. Selama 20 hari terakhir, `take` hanya berhasil 7 kali dan `drop` tidak pernah berhasil. Tindakan paling sering adalah berpindah.

## 2. Tujuan

- 9 tujuan dibuat, semuanya pada hari 1–3. Isinya serupa: mengumpulkan barang, menjelajah, dan berhubungan dengan individu lain.
- 1 revisi, oleh a06 pada hari 8.
- Tidak ada tujuan yang ditunda, diselesaikan atau ditinggalkan.
- **a04 tidak pernah punya tujuan.**

Catatan jauh lebih aktif: 224 perubahan, terdiri dari 219 tulisan baru dan 5 koreksi. Hampir semua individu menulis keadaan setiap hari, seperti buku harian.

## 3. Hubungan

- 39 pesan: 15 pada hari 1–10, 11 pada hari 11–20, 13 pada hari 21–30.
- 14 dari 39 pesan dibalas oleh penerimanya dalam tiga hari.
- 4 pesan tidak pernah dibaca penerimanya: dari a06 untuk a02 pada hari 24 dan 25, dan dari a10 untuk a08 pada hari 26 dan 28. Saat pesan itu tersedia, energi penerimanya sudah habis. Tidak adanya balasan di sini tidak berarti ditolak.
- 14 pasangan pernah berkirim pesan. 5 di antaranya dua arah.
- **a02 dan a06** adalah satu-satunya hubungan yang bertahan: 18 pesan dari hari 2 sampai 25. a06 mengirim 11, a02 mengirim 7.
- Pasangan dua arah lain hanya 2–3 pesan: a02–a07 (hari 4–11), a01–a05 (5–14), a01–a04 (17–22), a03–a05 (6–7).
- a08 dan a09 tidak pernah mengirim pesan.

Isi pesan berubah. Pada hari-hari awal isinya sapaan dan laporan keadaan. Mulai sekitar hari 11, hampir setiap pesan menanyakan hal yang sama, yaitu lokasi mana yang masih punya ruang. Tidak ada yang punya jawabannya.

Dua kali seorang individu mengirim ulang pesan lawan bicaranya hampir kata demi kata, termasuk sapaan yang ditujukan kepada dirinya sendiri: a02 pada hari 8 dan a04 pada hari 22.

## 4. Kesepakatan

Tidak ada kesepakatan. Ada beberapa ajakan dan niat yang disebut, tetapi tidak ada yang dijawab dengan persetujuan.

| Hari | Yang disebut | Tiga hari berikutnya |
|---|---|---|
| 6–7 | a06 mengajak a02 mengatur siapa yang mengambil dan menaruh barang. a02 mengusulkan menahan diri dari `drop`, atau menaruh fiber | a06 menaruh fiber pada hari 8 dan a02 pada hari 10. Keduanya gagal karena lokasi penuh |
| 7 | a06 berniat menaruh fiber atau pindah ke l4 | Menaruh fiber pada hari 8, gagal |
| 21–22 | a01 dan a04 saling mengajak berbagi informasi lokasi | a01 meninggalkan satu-satunya tanda di dunia ini pada hari 22, berisi keadaan dan permintaan info |
| 21–22 | a02 berniat pindah ke l3 dan membagikan hasil pengamatannya | Pindah pada hari 23. Tidak ada pesan lagi. Mulai hari 25 a02 tertunda karena energinya habis |

## 5. Barang yang mungkin berpindah tangan

Hanya 4 `drop` yang berhasil selama 30 hari. Dua di antaranya diikuti `take` barang yang sama oleh individu lain di lokasi yang sama dalam tiga hari, keduanya di l4: fiber dari a09 (hari 4) lalu a04 (hari 7), dan water dari a04 (hari 6) lalu a08 (hari 8). Unit barang tidak punya identitas, dan lokasi juga tumbuh kembali, jadi ini hanya kemungkinan.

## 6. Perpindahan, tidur dan diam

- 67 perpindahan: 16, 31 dan 20 per blok. 10 di antaranya dua langkah. a04 paling sering pindah (11 kali), a06 paling jarang (3 kali).
- Tidak ada yang tidur. Ada satu percobaan tidur (a09, hari 13), tetapi jawabannya tidak sah karena catatannya terlalu panjang.
- Memilih diam (`no_op`) 6 kali.
- 13 rencana dibuat, 7 di antaranya oleh a03. Langkah rencana dijalankan pada 12 hari-individu.

## 7. Hari audit: a01, hari 30

Diundi dari seed sebelum dunia dimulai.

- a01 berada di l3 dengan 1 water dan 1 fiber. Stok l3 penuh, water 2/2 dan fiber 3/3. Hadir a02, a03, a06 dan a09.
- Kesempatan `a01-d030-o1` dibuka dari kalender karena masih menunggu sejak hari 26.
- Permintaan tidak dikirim. Keputusan `budget_denied` dengan alasan `saldo_agent`. Tidak ada tindakan.
- a01 tertunda sejak hari 26, jadi hari audit ini jatuh di periode yang dibaca terpisah.

## Hari 25–30

Periode ini dipengaruhi energi yang habis, jadi tidak dibandingkan dengan hari 1–24. Dari 60 kesempatan, 25 dijawab, 20 sah dan 35 tertunda. Energi a02 habis paling awal (hari 25), disusul a01, a06 dan a08 (hari 26). a06 dan a02 juga dua pengirim pesan terbanyak, tetapi a08 tidak pernah mengirim pesan. Ini pengamatan dari satu dunia, bukan sebab-akibat.

## Biaya

43.662 Æ ($0,043662) dari 255 permintaan, rata-rata 171 Æ. 35 kesempatan yang tertunda tidak dikirim dan tidak berbiaya. Setiap tagihan di ledger dicocokkan satu per satu dengan catatan provider.

## Untuk dunia berikutnya

Ini bukan keputusan, hanya hal yang terlihat dan perlu dipilih pemilik sebelum dunia VPS dimulai:

1. Dengan aturan sekarang, dunia penuh dalam 7 hari dan tetap penuh. Dunia yang berjalan berbulan-bulan kemungkinan besar didominasi kebuntuan ini.
2. Cadangan biaya terburuk membuat sisa energi yang lebih kecil dari cadangan permintaan berikutnya tidak bisa dipakai. Pada run ini cadangannya 501–799 Æ. Angka ini bergantung pada panjang body, jadi bukan ambang tetap. Dengan tabungan di versi VPS, sisa ini tidak hangus, tetapi tetap menjadi batas bawah.
3. Biaya per permintaan naik seiring catatan bertambah. Dunia yang panjang akan makin mahal per hari.
4. Teks terlalu panjang masih penyebab utama jawaban tidak sah.

## Koreksi

Pada 29 Desember 2026 sebuah audit independen menghitung ulang ekspor publik run ini. Semua angka utama cocok. Bagian ini mengoreksi tiga hal dari versi pertama laporan: dunia penuh sejak hari 7, bukan sekitar hari 10; ada satu percobaan tidur yang tidak sah; dan satu dari 50 `drop` yang tidak berhasil adalah konflik. Laporan ini juga ditambah dengan biaya jawaban tidak sah, empat pesan yang tidak pernah dibaca, dan sifat cadangan biaya yang tidak tetap.

## Batas penafsiran

Satu dunia, satu seed, satu model. Pada uji ketiga, lima dari sepuluh permintaan yang identik menghasilkan jenis tindakan berbeda, jadi jalannya dunia ini hanya satu dari banyak kemungkinan. Motif tidak direkam dan tidak disimpulkan. Folder `dunia` berisi manifest, ID, status dan hitungan. Teks pribadi tetap di database run yang tidak masuk Git.
