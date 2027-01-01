# Rencana Paket 05: bekerja bersama

Disusun 1 Januari 2027.

**Dipilih pemilik:** ketiga bangunan sekaligus, manfaatnya tertulis di lokasi, dan lima dunia dengan tiga seed: `bersama` seed 47, 48, 49 serta pembanding `berbagi` seed 48, 49. Letaknya bengkel di `miru`, kebun di `selo`, jembatan `gimo`–`osta`. Dunia berbayar baru dimulai setelah pilot dinilai.

**Diubah pemilik pada hari yang sama:** lima dunia itu dibatalkan. Gantinya, dunia `berbagi-1` dilanjutkan dari hari 97 dengan aturan `bersama` sampai hari 250, tanpa rem biaya, dimulai sebelum pilot ditutup. Akibatnya, hanya ada perbandingan sebelum dan sesudah dalam satu dunia. Hasilnya di [catatan percobaan](../../docs/CATATAN-PERCOBAAN.md), bagian 18.

## Pertanyaan

Bila ada sesuatu yang menguntungkan semua orang tetapi terlalu berat dikerjakan sendirian, apakah agent mengerjakannya bersama tanpa disuruh?

Bangunan yang tidak pernah selesai adalah hasil yang sah.

## Kenapa perlu

Dunia `berbagi-1`, 97 hari: agent bisa memberi, meminta dan melihat isi tas teman, tetapi tetap bekerja sendiri.

| Bukti | Angka |
|---|---:|
| Pemberian yang bertujuan membuka ruang tas pemberi, menurut catatannya | semua 6 |
| Permintaan yang dipenuhi | 0 dari 3 |
| Tujuan yang menyebut orang lain atau kepentingan bersama | 0 dari 49 |

Setiap agent bisa memenuhi keinginannya sendiri. Berbagi tidak menguntungkan siapa pun.

## Apa yang sebenarnya dialami agent

| Pengamatan | `luas-guna`, 92 hari | `berbagi-1`, 97 hari |
|---|---:|---:|
| Tas penuh | 42% pengamatan | 49% pengamatan |
| Hari dengan tiga agent atau lebih di satu lokasi | 69 | 80, kebanyakan di `miru` |
| Alat dibuat, kebanyakan pengganti yang aus | 34 | 18 sampai hari 92 |
| Hari-agent di `gimo`, tepi jalur air | 53 | 8 |
| Batu diambil | 10 | 9 |

Akibatnya bagi rancangan:
- Mereka sering berkumpul, jadi kesempatan bekerja bersama ada.
- **Jembatan ke pulau kurang cocok sebagai yang pertama.** Hampir tidak ada yang datang ke tepi air, dan pulau tidak menyimpan barang yang tidak ada di darat.
- Pekerjaan yang terus berulang adalah membuat ulang alat yang aus tiap 30 hari. Bangunan yang meringankan itu punya manfaat nyata.

## Rujukan

| Sumber | Temuan | Dipakai untuk |
|---|---|---|
| [Tomasello dkk, 2012](https://www.journals.uchicago.edu/doi/full/10.1086/668207) | Kerja sama manusia diduga tumbuh dari saling membutuhkan, bukan dari kemurahan hati. Modelnya perburuan rusa: hasil bersama lebih besar daripada hasil sendiri | Manfaatnya harus lebih besar daripada bekerja sendiri |
| [Normann dan Rau, 2011](https://www.econstor.eu/bitstream/10419/48710/1/VfS_2011_pid_562.pdf) | Barang bersama yang butuh jumlah minimum lebih sering terwujud bila sumbangan orang sebelumnya terlihat: 75% dibanding 64% | Sumbangan setiap orang terlihat |
| [Li dkk, 2023](https://onlinelibrary.wiley.com/doi/10.1111/jpet.12616) | Kegagalan terutama karena salah koordinasi | Kemajuan pembangunan selalu tampak |
| [MAS-World, 2026](https://arxiv.org/abs/2612.46738) | Tim agent LLM yang lebih besar belum tentu membangun lebih baik, dan pesan bisa mengalahkan umpan balik | Tidak berharap berlebihan pada 10 agent |

Tiga yang pertama tentang manusia. Yang keempat memberi tugas membangun kepada agentnya, sedangkan kita tidak.

## Rancangan

Tindakan baru `build` (`item`): menyumbang satu unit barang ke bangunan di lokasi itu. Tempat bangunan sudah ada di peta dan terlihat oleh siapa pun yang hadir, dengan bahan yang masih kurang.

| Bangunan | Bahan | Manfaat setelah jadi | Letak |
|---|---|---|---|
| **Bengkel** | 5 serat, 3 kayu, 1 batu | alat yang dibuat di sana bertahan 90 hari, bukan 30 | `miru`, tempat mereka berkumpul |
| Kebun | 5 serat, 3 kayu, 1 tanah liat | barang di lokasi itu tumbuh dua kali lebih cepat | `selo` |
| Jembatan | 5 kayu, 3 serat, 1 batu | jalur air bisa dilewati siapa pun tanpa rakit | `gimo` |

- **Sendirian berat, bersama ringan.** Selama belum jadi, bangunan kehilangan satu unit setiap 4 hari. Simulasi dengan pekerja tiruan yang tekun, 7 seed, nilai tengah hari jadi:

| Pekerja | Bengkel | Kebun | Jembatan |
|---:|---:|---:|---:|
| 1 | 55 | 46 | tidak jadi dalam 150 hari pada 6 dari 7 seed |
| 2 | 21 | 22 | 23 |
| 3 | 16 | 10 | 15 |
| 5 | 10 | 9 | 14 |

Bahan semula 12 unit. Simulasi menunjukkan itu terlalu berat: tiga pekerja butuh sekitar 26 hari untuk bengkel, dan jembatan sering tidak jadi. Jumlahnya diturunkan menjadi 9 unit sebelum ada data model. Agent sungguhan diperkirakan lebih lambat daripada pekerja tiruan.

- Tidak ada larangan membangun sendirian. Yang membatasi hanya waktu dan pelapukan.
- Semua orang boleh memakai hasilnya, termasuk yang tidak menyumbang. Penumpang gelap adalah bagian dari pertanyaannya.
- Bangunan jadi bertahan 60 hari, lalu perlu dibangun lagi.
- Yang terlihat: bahan yang sudah ada, yang kurang, dan siapa menyumbang apa. Tanpa pujian atau peringkat.
- `give`, `ask` dan isi tas teman tetap ada, supaya hanya satu hal yang berubah.

Tidak ditambahkan: tugas membangun, hadiah, ketua, pembagian peran, lapar atau hukuman.

## Masalah lain yang ikut dibereskan: satu dunia tidak cukup

Sejauh ini setiap aturan hanya dijalankan satu kali. Karena itu kita tidak tahu mengapa alat di `berbagi-1` turun dari 34 menjadi 18: bisa karena aturannya, bisa juga kebetulan.

Usulan: setiap aturan dijalankan di beberapa dunia dengan seed berbeda. Satu dunia hanya sekitar US$0,15.

| Pilihan | Dunia baru | Perkiraan biaya | Yang bisa disimpulkan |
|---|---:|---:|---|
| Satu dunia | 1 | US$0,15 | contoh kejadian saja |
| Tiga seed, aturan baru saja | 3 | US$0,45 | seberapa sering bangunan jadi |
| Tiga seed, aturan baru dan pembandingnya | 5 | US$0,80 | apakah perubahan lebih besar daripada kebetulan |

Pembandingnya `berbagi`, dan seed 47 sudah ada.

## Ukuran, ditetapkan sebelum dunia dimulai

- Bangunan yang jadi, harinya, dan jumlah penyumbangnya.
- Penyumbang yang memakai hasilnya, dan pemakai yang tidak menyumbang.
- Apakah sumbangan pertama memancing sumbangan orang lain dalam 5 hari.
- Pesan, permintaan dan pemberian yang menyebut bangunan. Dibaca manual.
- Tujuan yang menyebut kepentingan bersama. Pembanding: 0 dari 49.
- Sumbangan yang alasannya hanya membuang barang, menurut catatan. Ini jebakan yang sudah terjadi pada `give`.

## Jebakan

1. Menyumbang bisa menjadi tempat sampah baru, seperti `give`. Karena itu hanya bahan yang masih kurang yang diterima.
2. Dunia `natural-1` sampai `natural-10` harus tetap terulang identik. Segelnya diambil sebelum kode berubah.
3. Setiap dunia butuh nama baru, karena nama membentuk nomor permintaan.
4. Kalimat aturan tidak boleh terdengar seperti tugas. Tes memeriksanya.
5. Batas belanja kunci US$2 per minggu dipakai bersama pilot. Dunia baru menunggu pilot dinilai.

## Urutan kerja

1. Pemilik memilih bangunan, cara mengetahuinya, dan jumlah dunia.
2. Segel perilaku lama, aturan `natural-11`, prompt, pengamat, pemantau.
3. Simulasi tanpa model untuk memeriksa hitungan kasar di atas, lalu dunia acak, uji kerusakan dan regresi penuh.
4. Pilot dinilai resmi, sekitar 1 Januari 19:45 WIB.
5. Uji pendek, lalu dunia baru satu per satu.
