# Apakah bicara sambil bertindak dan satu berkas saja membuat agent lebih banyak berkomunikasi dan bekerja bersama?

Ditulis sebelum dunia dijalankan, 2 Januari 2027. Lanjutan dari [uji pemeriksa](../pemeriksa-di-dunia/README.md).

## Yang diubah

Varian `bicara` (`natural-17`) sama dengan `pemeriksa`, dengan dua perbedaan:

| Perubahan | Alasannya, dari data sebelumnya |
|---|---|
| `message` dikirim bersama tindakan, tanpa memakai giliran. Tindakan `say` dihapus | Bicara memakai giliran sehari. Di tiga dunia pemeriksa hanya ada 7 pesan dari 888 tindakan |
| `AKU.md` menjadi satu-satunya berkas, 2.000 karakter dan 30 baris, selalu terlihat | Sekitar 96% tulisan ada di berkas topik, yang hanya dibuka 2 kali |

Pesan yang salah ditolak sendiri, tindakannya tetap berjalan. Isi semua berkas lama pindah ke `AKU.md` saat dunia disambung, dan pada ketiga dunia induk semuanya muat. Prompt hanya menjelaskan caranya, tidak menganjurkan bicara atau bekerja sama.

## Dunia

Enam dunia, hari 280 sampai 310, seed 47. Tiap pasangan melanjutkan dunia induk yang sama dan berjalan pada waktu yang sama.

| Induk, hari 280 | Pembanding, `pemeriksa` | `bicara` |
|---|---|---|
| `pemeriksa-1` | `lanjut-1` | `bicara-1` |
| `pemeriksa-2` | `lanjut-2` | `bicara-2` |
| `pemeriksa-3` | `lanjut-3` | `bicara-3` |

Bengkel dan kebun berdiri sampai hari 286 dan 298, jadi kesempatan membangun bersama terbuka lagi di semua dunia selama uji ini.

## Ukuran dan aturan keputusan

Jumlah tiga dunia `bicara` dibandingkan dengan jumlah tiga dunia `lanjut`, dan tiap pasangan dilaporkan terpisah.

**1. Apakah bicara sambil bertindak dipakai?** Dipertahankan bila pesan terkirim paling sedikit 3 kali pembanding, dan paling sedikit 5 pesan di tiap dunia `bicara`.

**2. Apakah pesannya saling menjawab?** Dihitung dari pesan yang disusul pesan balik dalam 3 hari. Disebut percakapan bila paling sedikit 20% pesan, dan ada di paling sedikit dua dunia. Di bawah itu, pesan disebut pengumuman saja.

**3. Apakah kerja bersama bertambah?** Jumlah dari pemberian yang berhasil, permintaan yang dipenuhi dalam 5 hari, dan bahan yang dipasang di bangunan. Disebut bertambah bila naik paling sedikit 50%, dan lebih tinggi di paling sedikit dua dari tiga pasangan. Banyak pesan tanpa kenaikan ini berarti agent lebih banyak bicara, bukan lebih bekerja sama.

**4. Apakah satu berkas cukup?** Dipertahankan bila paling sedikit 8 dari 10 agent di tiap dunia masih mengubah berkasnya, dan tidak ada kerugian di bawah ini.

**Kerugian.** Perubahan ditinjau ulang, bukan langsung dipakai, bila salah satu terjadi:

- jawaban sah di bawah 95%;
- tindakan yang gagal naik lebih dari 3 poin persen;
- keputusan bertambah lebih dari 15%;
- rencana yang dibuat turun lebih dari separuh;
- gabungan baru yang dicoba turun lebih dari separuh, bila pembandingnya paling sedikit 6.

Dilaporkan tanpa aturan: bangunan selesai, pasangan yang saling memberi, pesan yang isinya persis berulang, sebab pesan ditolak, baris yang dihapus atau digabung, dan biaya.

## Batas

- Dua perubahan berjalan bersama. Ukuran 1 dan 2 berasal dari cara bicara, tetapi ukuran 3 dan kerugian tidak bisa dibagi di antara keduanya.
- Agent hanya bisa bicara pada hari ia ditanya. Saat rencananya berjalan sendiri, ia diam.
- Pesan balik belum tentu jawaban, dan pemberian sesudah permintaan bisa kebetulan.
- Tiga pasangan, dan ketiga induknya berasal dari satu dunia yang sama sampai hari 250.
- Plafon US$0,35 untuk enam dunia. Bila plafon tercapai sebelum hari 310, pasangan dibandingkan sampai hari terakhir yang dicapai keduanya.

## Hasil, 2 Januari 2027

Uji selesai di VPS pukul 02.32 WIB. Pengaman plafon menghentikannya di 333.075 Æ (US$0,333): pasangan 1 dan 2 sampai hari 310, pasangan 3 sampai hari 309 di kedua sisinya. Replay keenam dunia identik, dan biaya dunia sama dengan ledgernya, tanpa anomali.

| | `lanjut`, 3 dunia | `bicara`, 3 dunia | Menurut aturan di atas |
|---|---:|---:|---|
| **1. Pesan terkirim** | 9 (5, 2, 2) | 305 (115, 101, 89) | dipakai |
| **2. Pesan yang disusul pesan balik dalam 3 hari** | 3/9 | 227/305 = 74% (85, 74, 68) | percakapan |
| **3. Kerja bersama** | 95 (30, 30, 35) | 111 (32, 37, 42), naik 17% | **tidak disebut bertambah**, batasnya 50% |
| pemberian berhasil | 20 (4, 6, 10) | 39 (7, 13, 19) | |
| permintaan dipenuhi | 1 dari 19 | 10 dari 25 | |
| bahan dipasang | 74 (26, 24, 24) | 62 (23, 21, 18) | |
| **4. Agent yang mengubah berkasnya** | 30 dari 30 | 30 dari 30 | satu berkas dipertahankan |

| Kerugian yang diawasi | `lanjut` | `bicara` | |
|---|---:|---:|---|
| Jawaban sah | 98,6% | 98,8% | aman |
| Tindakan gagal | 55/876 = 6,3% | 45/879 = 5,1% | aman |
| Keputusan | 789 | 776 | aman |
| Rencana dibuat | 37 | 47 | aman |
| Gabungan baru dicoba | 6 | 9 | aman |

Ukuran lain, tanpa aturan keputusan yang ditetapkan sebelumnya, jadi hanya petunjuk:

| | `lanjut` | `bicara` |
|---|---:|---:|
| Bangunan selesai | 2, keduanya kebun | 2, keduanya kebun |
| Pasangan yang saling memberi | 1 | 5 |
| Barang diambil lalu ditaruh lagi dalam 3 hari | 112/293 = 38% | 144/285 = 51% |
| Baris baru yang ditolak karena berkas penuh | 102/314 = 32% | 198/534 = 37% |
| Biaya | 145.815 Æ | 187.260 Æ, naik 28% |
| Token masuk / keluar per keputusan | 3.322 / 179 | 3.929 / 210 |

### Yang terbaca dari isinya

- **Ucapan cocok dengan tindakan.** Dari 94 kalimat berbentuk "aku ambil/taruh/pasang 1 barang", 93 memang dilakukan hari itu. Hanya 2 pesan berisi sama persis dengan pesan sebelumnya, dan 9 dari 314 pesan ditolak.
- **Isinya soal barang.** 161 pesan menyebut ruang bawaan atau bawaan penuh, 105 menyebut bangunan.
- **Kabar tidak sampai ke yang perlu.** Bengkel tidak selesai di satu pun dari enam dunia. Di `bicara-1` ia hanya kurang satu batu pada hari 298. Di keti selalu ada batu, dan `a04` menaruhnya di sana tiga kali untuk mengosongkan ruang. `a06` akhirnya mengambil satu dari gimo dan memasangnya pada hari 304, tetapi bahan lain sudah mulai lapuk. `a03` di neru masih meminta batu sampai hari 309, karena tidak ada yang memberi tahu bahwa batunya sudah terpasang.
- **`AKU.md` menjadi buku harian yang berhenti.** Di akhir uji, 273 dari 567 barisnya berasal dari sebelum hari 281, dan kebanyakan berisi tindakan hari itu, misalnya "drop 1 fiber untuk ruang". Berkasnya penuh, sehingga baris baru ditolak.

### Kesimpulan

`bicara` dipakai sebagai dasar berikutnya. Agent berbicara jauh lebih banyak dan saling menanggapi, tanpa kerugian yang diawasi. Belum ada bukti bahwa kerja bersama bertambah: pemberian dan permintaan yang dipenuhi naik, pemasangan bahan turun, dan bangunan yang selesai sama.
