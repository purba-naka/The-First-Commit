# Catatan percobaan dunia Natural

Keadaan per 1 Januari 2027, 20:10 WIB. Berisi angka, keputusan dan batasnya, tanpa isi pesan atau catatan agent.

## Ringkasan

1. **Dunia bisa berjalan dan dihitung dengan benar.** Biaya cocok dengan ledger dan replay identik di semua dunia yang diperiksa penuh.
2. **Agent memang berkomunikasi.** Jalur pesan bekerja. A2A tidak dibutuhkan.
3. **Model sangat menentukan perilaku.** Dengan aturan, prompt, seed dan energi yang sama, DeepSeek rajin mencatat dan mengirim pesan, sedangkan GPT-6 Luna jarang melakukan keduanya.
4. **Ada cacat aturan pada tinjauan rencana.** Langkah terakhir sering tidak pernah dijalankan. Terjadi pada kedua model. Sudah diperbaiki di Paket 02, yang kini diuji di dunia percobaan baru.
5. **Dunia awal cenderung mandek.** Barang cepat penuh dan hampir tidak punya kegunaan. Di pilot, agent sering mencoba menaruh barang di lokasi yang sudah terlihat penuh.
6. **Pilot 72 hari lulus semua 11 syarat resmi.** Latihan 5 lulus pada percobaan kedua, percobaan pertamanya gagal.
7. **Agent mau membangun bersama tanpa disuruh.** Di satu dunia, lima kali bangunan jadi, dan dua yang roboh dibangun lagi.

Setiap temuan berasal dari satu sampai tiga dunia. Tidak ada yang membuktikan sebab-akibat, kecuali disebut khusus.

## Daftar dunia

| Dunia | Model | Aturan, prompt | Seed | Hari | Jawaban sah | Biaya | Status |
|---|---|---|---:|---:|---:|---:|---|
| [Observasi 30 hari](../experiments/natural-observasi-30-live/hasil.md) | deepseek-v4.1-flash-1214 | natural-3, alam-id-4 | 46 | 30 | 225/255 | 43.662 Æ | selesai |
| [Pilot](../experiments/pilot-3-hari/rancangan.md), di VPS | deepseek-v4.1-flash-1214 | natural-5, alam-id-8 | 47 | 72 | 685/693 | 126.348 Æ | selesai, lulus evaluasi resmi |
| Uji lokal Luna | cx/gpt-6-luna | natural-5, alam-id-8 | 47 | 6 | 55/55 | 10.619 Æ | selesai |
| Dunia percobaan Luna, di VPS | cx/gpt-6-luna | natural-5, alam-id-8 | 47 | 106 | 821/821 | 157.516 Æ | dihentikan, diarsipkan utuh |
| Dunia percobaan Luna kedua, di VPS | cx/gpt-6-luna | natural-6, alam-id-9 | 47 | 83 | 714/714 | 138.255 Æ | dihentikan, diarsipkan utuh |
| Uji pendek dunia luas, lokal | cx/gpt-6-luna | natural-9, alam-id-12 | 47 | 17 | 154/155 | tidak dibandingkan | selesai |
| Dunia percobaan Luna ketiga, di VPS | cx/gpt-6-luna | natural-9, alam-id-12 | 47 | 58 | 530/530 | lihat arsip | dihentikan, diarsipkan utuh |
| Dunia percobaan DeepSeek `luas-guna` | deepseek-v4.1-flash-1214 | natural-9, alam-id-12 | 47 | 92 | 721/735 | 137.621 Æ | selesai, diarsipkan |
| `berbagi-1` | deepseek-v4.1-flash-1214 | natural-10, alam-id-13 | 47 | 97 | 761/769 | 150.188 Æ | selesai, induk `bersama-1` |
| `bersama-1`, lanjutan `berbagi-1` | deepseek-v4.1-flash-1214 | natural-11, alam-id-14 | 47 | 98 sampai 250 | 1.180/1.202 | 259.176 Æ | selesai |
| Uji energi Luna | cx/gpt-6-luna | natural-5, alam-id-8 | 47 | 10 | 88/88 | 16.297 Æ | selesai |

1 Æ = US$0,000001. Tiga uji LLM pendek sebelum observasi 30 hari ada di `experiments/natural-llm-*`.

## Urutan pekerjaan

### 1. Alat pengamat offline (30 Desember)

- Kode: [experiments/natural-pasca-pilot](../experiments/natural-pasca-pilot/README.md), commit `03b4688`.
- Membaca ekspor ringkas, salinan dunia, atau potongan event. Tidak memanggil model dan tidak menyentuh ledger.
- Seed 46 cocok dengan laporan yang sudah diaudit. Biaya per permintaan naik dari 116 ke 191 Æ antara hari 1–5 dan 16–20. Sekitar 85% kenaikannya berasal dari input yang makin panjang.

### 2. Audit alat itu

- Auditor menemukan lima masalah. Semuanya nyata dan diperbaiki di `8903ccd`.
- Dua yang terpenting: biaya yang hilang sempat terlihat lunas, dan hitungan periode awal bisa berubah oleh data sesudahnya.
- Tes auditor asli 7/7, tes terarah 145/145 di Linux, regresi 955 lulus.

### 3. Apakah agent saling berkomunikasi

Pilot, hari 1–27:

| Ukuran | Hasil |
|---|---|
| Pesan terkirim | 33 dari 34 percobaan |
| Masuk konteks penerima, pesan hari 1–26 | 31 dari 31, semuanya keesokan harinya |
| Isinya disebut penerima, dibaca manual | 25 dari 31 |
| Dibalas pada hari dibaca | 10 dari 31 |
| Pasangan | 14, delapan di antaranya dua arah |

Yang macet adalah tindak lanjut. Tidak ada barang yang terbukti berpindah tangan sesudah pesan, karena dunia belum punya tindakan memberi langsung.

Dengan salinan dunia yang lengkap, angka pilot hari 1–20 juga terverifikasi: 190/191 sah, 29.734 Æ, 12/53 penempatan.

### 4. Router Pupuk

- Dari 56 model yang terdaftar, 30 menjawab. Sisanya kehabisan kuota, dicabut aksesnya, atau menolak permintaan.
- Dipilih `cx/gpt-6-luna`: 4/4 keputusan sah pada uji awal, dan selalu melaporkan biaya.
- Tarif tidak diumumkan. Dari biaya di setiap jawaban didapat US$0,10 input, US$0,01 cache dan US$0,50 output per 1 juta token. Setiap jawaban dicocokkan lagi, dan selisih menghentikan pengiriman.
- Model `cu/` tampak menyisipkan teks tersembunyi, jadi tidak cocok untuk agent tanpa persona.
- Kode adapter: cabang lokal `pupuk`, commit `fa3bc97`, regresi 985 lulus. Jalur CosmosIn tidak berubah.

### 5. Dunia percobaan Luna di VPS

Terpasang terpisah dari pilot: folder, pengguna, ledger dan layanannya sendiri. Batasnya 3 juta token, tanpa tanggal berhenti.

Keutuhan data hari 1–106: 11 dari 11 pemeriksaan evaluator lulus, 1.198.767 token.

| Temuan | Angka |
|---|---|
| Rencana selesai | 1 dari 55 |
| Rencana terpotong tepat di langkah terakhir | 36 dari 55 |
| Pesan terkirim | 34, dengan 35 hari berturut-turut tanpa pesan |
| Berkirim pesan sesudah menerima pesan | 17 dari 32 keputusan |
| Memulai sendiri saat ada teman | 18 dari 674 keputusan |
| Tas penuh sesudah hari 10 | 904 dari 913 pengamatan |
| Barang terpakai | 2 unit |
| Keputusan yang hanya diam atau mengamati | 366 dari 821 |
| Catatan ditulis | 3 |

Tujuh giliran a10 pada hari 100–106 tertunda karena pengaturan jatah harian, bukan pilihannya. Pisahkan saat membaca hasil.

### 6. Kenapa Luna berbeda dari DeepSeek

Hari 1–10:

| | Luna, energi 6.666 | Luna, energi 20.000 | DeepSeek, pilot | DeepSeek, seed 46 |
|---|---:|---:|---:|---:|
| Catatan | 4 | 1 | 93 | 84 |
| Pesan terkirim | 1 | 1 | 12 | 15 |
| Diam atau mengamati | 18% | 31% | 8% | 7% |
| Mencoba menaruh barang | 4 | 3 | 24 | 19 |

Energi awal bukan penyebab utamanya. Perbedaannya berasal dari model beserta cara penyedianya menyajikannya. Belum dipisahkan: mode berpikir, tingkat keacakan bawaan, dan identitas model di balik nama di router.

Jawaban model juga tidak tetap. Dari 10 masukan hari pertama yang persis sama, 6 menghasilkan tindakan identik.

### 7. Paket 02, rencana bertahan (31 Desember)

- Kode: cabang lokal `rencana`, commit `9d19603`, aturan `natural-6`, prompt `alam-id-9`.
- Tindakan lain hanya menunda rencana. Agent melanjutkannya dengan `continue_plan`. Tinjauan jatuh sesudah N langkah dijalankan, bukan sesudah N hari.
- Regresi 1.104 lulus dan 18 dari 18 kerusakan yang disisipkan tertangkap tes. Lima dunia lama, 11.737 event, tetap terulang identik.
- Dunia percobaan Luna dimulai lagi dari hari 0 pada 02:32 WIB. Sampai hari 36 ada 7 rencana: 5 selesai, 1 gagal, 1 aktif. Dunia lama pada hari yang sama: 19 rencana, 1 selesai.
- Kelima rencana yang selesai meminta tinjauan sesudah N langkah pada rencana N langkah. Di aturan lama langkah terakhirnya jatuh pada hari tinjauan dan terpotong oleh keputusan sah.
- `continue_plan` pertama kali dipakai model sungguhan pada hari 40, oleh a07 di tengah rencana 7 langkah. Baru satu kejadian.
- Pesan terkirim 33, dunia lama 13. Kenaikannya hampir seluruhnya dari a10, yang mengirim 19. Isinya tawaran bantuan dan penolakan sopan. Tidak ada yang menyatakan butuh barang.
- Tas penuh pada 256 dari 260 pengamatan hari 11–36, dan tidak ada barang yang terpakai.

### 8. Latihan 5 pilot, reboot (31 Desember)

- Reboot pukul 01:30 WIB. Layanan pilot hidup sendiri, hari 31 ditutup tepat waktu, dan 292 transaksi tuntas.
- Hasilnya tetap tercatat **GAGAL**. Pengawas perlu menunggu sampai sekitar 70 menit, tetapi batas waktunya sendiri 45 menit, sehingga systemd menghentikannya sebelum sempat menilai.
- Pemilik menyetujui pengulangan. Batas waktu pengawas menjadi 90 menit. Kode pengawas dan pilot tidak diubah. Catatan gagal disimpan sebagai `gagal-1-latihan-5.txt`.
- Pengulangan, reboot pukul 03:32 WIB: **LULUS**, dicatat pengawas pukul 04:30 WIB. Layanan hidup sendiri, hari 33 ditutup tepat waktu dengan 10 permintaan, dan semua kontainer lain kembali. Laporan pilot harus menyebut kedua percobaan.

### 9. Laporan akhir dunia Luna kedua, hari 1–83

| | Pertama, natural-5 | Kedua, natural-6 |
|---|---:|---:|
| Rencana dibuat | 46 | 23 |
| Rencana selesai | 1 | 18 |
| Rencana gagal / terganti | 13 / 29 | 2 / 0 |
| Pesan terkirim | 23 | 85, dan 55 di antaranya dari a10 |
| Hari terakhir ada lokasi baru | 58 | 15 |
| Barang terpakai | 2 | 0 |
| Biaya | 125.933 Æ | 138.255 Æ |

- Dua kali agent ditinjau di tengah rencana, dua-duanya memilih `continue_plan`.
- 11 dari 11 pemeriksaan evaluator lulus, 1.108.561 token. Dunia berhenti karena jatah harian habis.

### 10. Paket 03, dunia luas dan barang berguna (31 Desember)

- Alasan: agent tidak dilarang bergerak (0 dari 131 gerakan gagal), tetapi kelima lokasi habis dilihat dalam 15 hari dan barangnya tidak berguna.
- Isi: 12 lokasi bercabang yang tidak diberitahukan, ingatan lokasi otomatis, lima barang, dan empat alat yang resepnya harus ditemukan. Tanpa misi, hadiah, lapar atau hukuman.
- Kode: cabang lokal `dunia-luas`, commit `2a58e62`. Varian `luas`, `guna` dan `luas-guna` bisa diuji terpisah.
- Beda dari rancangan: menaruh barang tidak pernah gagal karena lokasi penuh, dan rakit tidak ada di varian `guna`.
- Tes: 1.233 tes utama dan 97 tes pengamat lulus, 30 dari 30 kerusakan tertangkap, 10 dunia lama terulang identik.
- Uji pendek Luna, 17 hari: 5 gabungan dicoba dan semuanya berhasil, 12 lokasi didatangi, tanpa satu pun pesan.

### 11. Dunia Luna ketiga (`luas-guna`), analisis sementara hari 1–58

| | Kedua, natural-6 | Ketiga, natural-9 |
|---|---:|---:|
| Perpindahan, dan bagian ke lokasi baru | 233, 17% | 134, 37% |
| Hari terakhir ada lokasi baru | 15 | 57 |
| Alat dibuat | 0 | 13: 7 keranjang, 5 rakit, 1 perkakas |
| Pesan terkirim | 61 | 0 |
| Æ per keputusan | 190 | 258 |

- Kelima alat yang aus dibuat lagi oleh pemiliknya, jenis yang sama, dalam 1–8 hari.
- Tidak ada agent yang mengenal lebih dari satu resep. Hanya 3 dari 16 percobaan yang tidak menghasilkan apa-apa. Kendi belum ditemukan.
- Pada 357 dari 866 hari-pasangan bertemu, salah satunya tahu resep yang tidak diketahui yang lain. Tidak ada yang mengatakannya.
- 200 dari 580 tindakan adalah mengamati, dan 67 di antaranya saat semua tetangga sudah dilihat dalam 3 hari terakhir.
- Rakit baru dua kali dipakai menyeberang, keduanya oleh a10.
- 530/530 jawaban sah, 136.878 Æ, 11 dari 11 pemeriksaan evaluator lulus.

### 12. Pindah dari Pupuk ke CosmosIn (1 Januari 2027)

- 31 Desember malam, Pupuk berhenti mendaftar seluruh model `cx/`, termasuk `cx/gpt-6-luna`. Pemilik memutuskan berhenti memakai Pupuk dan model GPT.
- Dunia Luna ketiga berhenti di hari 58 dan diarsipkan utuh sebagai `coba-3`. Percobaan memajukan jatahnya dibatalkan otomatis, dan catatan biayanya identik dengan cadangan.
- Kunci Pupuk sudah dihapus dari VPS.
- Dunia baru mulai 1 Januari 00:26 WIB dari hari 0: `deepseek-v4.1-flash-1214`, aturan `luas-guna`, seed 47, batas 3 juta token. Commit `24aecdb`.
- Kuncinya sama dengan pilot. Karena itu `first-commit-coba-jeda` menghentikan percobaan 100 detik sebelum pilot membuka hari, lalu melanjutkannya. Penjaga ini mati sendiri setelah pilot ditutup.
- Batas token kini memakai ukuran permintaan terbesar yang mungkin (60.000), karena jendela model ini 1 juta token.

### 13. Laporan akhir dunia DeepSeek `luas-guna`, hari 1–92

- 721/735 jawaban sah, 137.621 Æ, 11 dari 11 pemeriksaan evaluator lulus. Diarsipkan sebagai `coba-4`.
- 34 alat dari 93 percobaan gabungan. 39 percobaan gagal karena bahannya tidak dibawa.
- 89 rencana: 33 selesai, 51 gagal, 5 aktif. Saat ditinjau, 111 kali dilanjutkan dan 4 kali ditunda.
- 4,3 lokasi per agent, 1 pesan.

### 14. Paket 04, berbagi (1 Januari 2027)

- [Rencana](../experiments/rancangan/paket-04-memberi-langsung.md). Pemilik memilih arah berbagi, dan isi tas serta alat teman terlihat. Aturan `natural-10`, prompt `alam-id-13`, varian `berbagi`.
- 1.332 tes utama dan 98 tes pengamat lulus, 22 dari 22 kerusakan tertangkap, 11 salinan dunia lama terulang identik.
- Awal pertama gagal: 0 dari 10 jawaban, HTTP 409, tanpa biaya. Nama dunia `coba` sudah pernah dipakai pada kunci yang sama, sehingga nomor permintaannya bentrok. Kini setiap dunia punya nama sendiri.
- Dunia `berbagi-1` mulai pukul 02:27 WIB. Jatah bersama 300.000 Æ per 24 jam, energi agent tetap 20.000.

### 15. Laporan akhir dunia `berbagi-1`, hari 1–97

Selesai pukul 02:53 WIB karena batas token. 761/769 sah, 150.188 Æ, 11 dari 11 pemeriksaan evaluator lulus. Dibandingkan pada hari 1–92, model, seed dan energi sama:

| | `luas-guna` | `berbagi` |
|---|---:|---:|
| Rencana selesai / gagal | 33 / 51 | 48 / 47 |
| Alat dibuat | 34 | 18 |
| Pemberian berhasil | tidak ada tindakannya | 5 dari 9 |
| Permintaan, dan yang dipenuhi | tidak ada tindakannya | 3, tidak satu pun dipenuhi |
| Pesan | 1 | 5 |
| Lokasi per agent | 4,3 | 4,0 |

- Enam pemberian (satu lagi di hari 96) semuanya terjadi saat tas pemberi penuh atau hampir penuh. Catatan pemberinya menyebut tujuannya: membuka ruang. Jadi `give` dipakai sebagai cara membuang barang, bukan menolong.
- Kelima pesan bertanya atau menjawab soal resep. a06 menjawab a04 dengan dua resep yang benar. a04 memegang batu dan kayu tersedia di lokasinya, tetapi sampai hari 97 ia tidak mencoba batu + kayu.
- Penurunan jumlah alat belum bisa dijelaskan. Baru satu dunia per aturan.

### 16. Hasil resmi pilot, hari 1–72

Ditutup 1 Januari 19:41 WIB. `evaluasi.py` memberi kode 0, semua 11 syarat lulus.

| Syarat | Hasil |
|---|---|
| 72 hari ditutup berurutan | 72/72 |
| Jawaban sah ≥ 90% | 685/693 (98,8%) |
| Tertunda ≤ 5%, tanpa jawaban ≤ 5% | 0 dan 0 |
| Teks terlalu panjang ≤ 2% | 2/693 (0,3%) |
| Ledger bersih, memuat semua permintaan, tidak ganda, tidak ada yang belum jelas, biaya cocok | kelimanya lulus, 126.348 Æ |
| Replay | identik |

Latihan 1 sampai 8 lulus. **Latihan 5 dijalankan dua kali:** percobaan pertama tercatat GAGAL karena pengawasnya dihentikan oleh batas waktunya sendiri, 45 menit. Pemilik menyetujui ulangan dengan batas 90 menit, dan ulangan itu lulus. Kedua catatannya disimpan.

Perilaku:

- 549 dari 720 pengamatan (76%) terjadi di lokasi yang penuh, dan 473 (66%) dengan tas penuh.
- Menaruh barang berhasil 35 dari 193 kali. 156 gagal padahal lokasinya sudah penuh sejak pengamatan pagi.
- Pesan per 24 hari: 28, 52, 83.
- 39 rencana, tidak satu pun selesai: 31 `replaced`, 4 gagal, 3 dibatalkan, 1 masih aktif. Sebagian `replaced` berasal dari cacat aturan di bawah.
- Lokasi baru terakhir di hari 49.

### 17. Paket 05, bekerja bersama (1 Januari 2027)

- [Rencana](../experiments/rancangan/paket-05-bekerja-bersama.md). Aturan `natural-11`, prompt `alam-id-14`, varian `bersama`: bengkel di `miru`, kebun di `selo`, jembatan `gimo`–`osta`.
- Pemilik membatalkan rencana lima dunia. Gantinya, dunia `berbagi-1` dilanjutkan dari hari 97 dengan aturan baru sebagai `bersama-1`, rem biaya dilepas, sampai hari 250. Commit `77a1815`.
- 1.405 tes utama dan 99 tes pengamat lulus. Dunia lama terulang identik.
- Arsip lama di VPS dihapus setelah 61 berkasnya cocok dengan salinan lokal. Yang tersisa di VPS: pilot, `bersama-1`, dan induknya `arsip/berbagi-1`.

### 18. Laporan akhir dunia `bersama-1`, hari 98–250

Selesai pukul 19:57 WIB. 1.180/1.202 sah, 259.176 Æ sama dengan ledger, replay identik.

| Bangunan | Jadi | Bertahan sampai | Bahan dipasang oleh |
|---|---:|---:|---|
| Kebun, `selo` | 139 | 199 | a08 8, a05 5 |
| Bengkel, `miru` | 143 | 203 | a02 8, a07 4, a01 3, a08 2, a10 1 |
| Jembatan, `gimo` | 191 | 251 | a09 11, a07 4 |
| Bengkel, dibangun lagi | 226 | 286 | a03 6, a08 4, a10 3 |
| Kebun, dibangun lagi | 238 | 298 | a05 8, a07 5, a09 4 |

| | Hari 1–97 | Hari 98–250 |
|---|---:|---:|
| Permintaan barang yang dipenuhi | 0 dari 3 | 3 dari 5 |
| Pemberian berhasil | 6 dari 10 | 9 dari 17 |
| Pesan | 5 | 0 |
| Tujuan yang menyebut bangunan | 0 dari 51 | 29 dari 71 |
| Tujuan yang menyebut agent lain | 0 dari 51 | 0 dari 71 |
| Pindah per 100 hari-agent | 11,5 | 16,2 |
| Alat dibuat per 100 hari-agent | 2,2 | 1,0 |
| Rencana selesai, dari yang ditutup | 50 dari 104 | 47 dari 137 |
| Æ per keputusan | 195 | 216 |

- 76 bahan dipasang oleh 8 dari 10 agent. a04 dan a06 tidak memasang apa pun.
- Sumbangan pertama diikuti agent lain dalam 5 hari pada 3 dari 5 pembangunan.
- 30 dari 76 pemasangan terjadi saat tas penuh. Sebagian catatan a02 dan a10 menyebut tujuannya membuka ruang. Ada juga yang sengaja mencari bahan: a10 mengambil batu di `keti` untuk bengkel (hari 134–143), dan a05 mengambil tanah liat di `lumi` untuk kebun (hari 212–223), lewat jembatan buatan a09 dan a07.
- Kebun paling terpakai: 22 dari 44 pengambilan selama kebun pertama berdiri dilakukan oleh bukan penyumbangnya. Jembatan diseberangi 7 kali oleh a09, a05 dan a01. Di bengkel hanya dibuat 1 alat selama kedua masanya.
- a06 mengejar bangunan yang tidak ada di `hura`, `keti` dan `vosa` pada hari 220 sampai 242.

Batasnya: satu dunia, dan perbandingannya sebelum-sesudah. Energi agent juga naik dari sekitar 5.000 menjadi 50.000 di hari 98, jadi perubahan perilaku tidak bisa dikaitkan hanya dengan bangunan.

### 19. Interaksi antar-agent, hari 1–250 (`berbagi-1` lalu `bersama-1`)

Dibaca dari event dan catatan agent.

- **Pertemuan:** 41 dari 45 pasangan pernah bertemu. Terbanyak a04–a06 102 hari, a08–a10 87, a05–a09 79, a03–a07 75, a02–a05 72. Dari 360 perpindahan, hanya 11 pasangan berpindah pada hari dan jalur yang sama.
- **Pesan:** 5, semuanya sebelum hari 98 dan semuanya soal resep. a04 mencatat akan menjawab a09 setelah tahu, tetapi tidak pernah menjawab.
- **Pengetahuan tidak terbukti berpindah:** a06 memberi a04 dua resep yang benar di hari 82. a04 baru mencobanya di hari 110 dan 145, dan catatannya saat itu memperlakukannya sebagai percobaan biasa.
- **Permintaan:** 8. Tiga dipenuhi (a06 dua kali, a08 sekali). Dua dicoba dipenuhi tetapi tas peminta penuh. Tiga, semuanya sebelum hari 98, tidak dipenuhi.
- **Pemberian:** 15 berhasil. 11 terjadi saat pemberi butuh ruang, 3 menjawab permintaan, 1 untuk bangunan (a02 memberi kayu ke a08 sehari sebelum kebun jadi).
- **Koordinasi lewat bangunan:** agent membaca sisa bahan dan mengisi yang kurang. Tanpa pesan, pekerjaannya kadang ganda: a07 pergi ke `selo` mencari batu untuk jembatan pada hari yang sama a09 memasang batu itu.
- **Kebiasaan yang berbeda:** a05 menetap di kebun (221 dari 250 hari), a07 memasang di ketiga bangunan, a09 memasang 11 dari 15 bahan jembatan, a04 dan a06 paling banyak mencoba gabungan dan tidak memasang bahan.

## Cacat aturan yang ditemukan

Berlaku untuk `natural-5` dan sebelumnya, termasuk pilot. Diperbaiki di `natural-6`.

Rencana N langkah berjalan pada hari D+1 sampai D+N. Bila agent meminta ditinjau setelah N hari, tinjauannya jatuh pada D+N, yaitu hari langkah terakhir. Setiap keputusan baru yang sah menutup rencana, jadi langkah terakhir tidak pernah jalan dan tercatat `replaced`.

- Luna: 36 dari 38 rencana yang terganti.
- Pilot, hari 1–29: 3 dari 18. Sisanya terputus lebih awal, terutama oleh perubahan setempat atau pesan masuk.

Karena itu `replaced` tidak boleh dibaca sebagai berubah pikiran.

## Keputusan yang berlaku

- Pilot sudah ditutup dan dinilai. Dunianya tidak diteruskan menjadi dunia utama.
- A2A tidak dipakai. Ia berguna bila nanti ada agent dari sistem lain.
- Agent tidak diberi misi, persona, hadiah sosial, atau kewajiban mencatat.
- Kunci CosmosIn tetap disimpan. Pupuk dan model GPT tidak dipakai lagi.
- Satu perubahan aturan per dunia, supaya pengaruhnya bisa dibaca.

## Langkah berikutnya

| Urutan | Pekerjaan | Kapan |
|---:|---|---|
| 1 | Cabang `bersama` (memuat `pupuk`, `rencana`, `dunia-luas`, `berbagi`) dan catatan ini digabungkan ke `main` | selesai 1 Januari 2027 |
| 2 | Lepas pengawas latihan pilot dari VPS | menunggu keputusan pemilik |
| 3 | Ulangi `bersama` dan pembandingnya di beberapa seed, untuk memisahkan pengaruh aturan dari kebetulan | belum diminta, perlu persetujuan biaya |

## Letak data

Salinan dunia memuat teks agent, jadi hanya disimpan lokal di klon `tfc-pasca-pilot`, folder `runs/masukan`. Aslinya ada di VPS dan `runs/`. Jangan menghapus klon itu sebelum datanya dipindahkan.

| Salinan | 16 karakter awal SHA-256 |
|---|---|
| Seed 46, 30 hari | `59dfc78c9948be70` |
| Pilot, sampai hari 27 | `a314e7e7c02dadbc` |
| Pilot, sampai hari 29 | `f40c240e3570bbb9` |
| Luna VPS, sampai hari 106 | `54cb95575f3d057a` |
| Ledger Luna VPS | `1837b914b97000e1` |
| Luna kedua VPS, sampai hari 83 | `2c9f6a6213173cf7` |
| Ledger Luna kedua VPS | `602147050acb9751` |
| Pilot, 72 hari (`pilot-akhir`) | `db22d51c3bf29deb` |
| `berbagi-1`, 97 hari | `7db0919ac10f5d91` |
| `bersama-1`, hari 98–250 (`bersama-1-akhir`) | `46d4e65b83800978` |
| Arsip VPS yang dihapus (`arsip-vps/arsip.tar`) | `627218e74be89682` |
| Luna, uji energi | `336d3683aca9adfa` |
| Luna, uji lokal | `2bb529df87364fa6` |

Hasil hitungannya ada di folder `runs/` pada klon yang sama, misalnya `coba-106` dan `s47-h01-h27`.
