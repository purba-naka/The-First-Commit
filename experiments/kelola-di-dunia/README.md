# Apakah skill mengelola ingatan membuat agent merawat ingatannya sendiri?

Ditulis sebelum dunia dijalankan, 2 Januari 2027. Lanjutan dari [uji bicara](../bicara-di-dunia/README.md).

## Mengapa

Agent sudah boleh mengubah, menggabungkan dan menghapus isi `AKU.md`, tetapi jarang melakukannya. Dari tiga dunia `bicara`, hari 280 sampai 310:

| Keadaan | Angka |
|---|---:|
| Berkas terisi 85% atau lebih, lalu agent membebaskan ruang | 38 dari 458 = 8,3% |
| Hari merapikan yang dipakai untuk membebaskan ruang | 5 dari 89 |
| Tulisan baru yang berupa catatan harian, misalnya "Hari 255: drop 1 fiber" | 540 dari 558 = 96,8% |
| Baris baru yang ditolak karena penuh | 198 dari 534 = 37% |

Pemilik proyek menolak penghapusan otomatis oleh dunia, karena ingatan itu milik agent. Yang diberikan adalah alat untuk mengalokasikannya, dan panduan yang boleh ia ubah.

## Yang diubah

| Varian | Isi |
|---|---|
| `kotak` (`natural-18`) | Seperti `bicara`. `AKU.md` tetap 2.000 karakter dan 30 baris, tetapi terbagi dalam kotak. Agent menentukan nama, jatah, dan nasib baris saat kotak penuh: `tolak` atau `lepas_tertua`. Semua dimulai dengan satu kotak `umum` yang menolak |
| `kelola` (`natural-19`) | Seperti `kotak`, ditambah `KELOLA.md`. Panduan ini milik agent, dan boleh ia ganti atau kosongkan |

Isi awal `KELOLA.md` sama untuk semua agent:

> Sebelum menulis satu baris: apakah ini masih berguna sepuluh hari lagi, atau sudah terlihat di keadaan hari ini? Adakah baris lama tentang hal yang sama yang bisa diperbaiki atau digabung? Saat merapikan: baris mana yang sudah lewat atau tidak benar lagi, dan mana yang pernah kupakai untuk memilih? Kotak mana yang terlalu sempit, dan mana yang tidak terpakai? Apakah panduan ini masih cocok untukku?

Panduan tampil pada hari merapikan, saat berkas atau satu kotak `tolak` terisi 85%, sesudah perubahan ditolak, atau saat agent membukanya. Di hari lain hanya nama dan ukurannya yang terlihat.

**Ini pengecualian dari aturan tanpa nasihat, atas keputusan pemilik.** Panduannya hanya membahas ingatan, dan tidak menyebut bekerja sama, berbagi, bicara atau membangun. Perbaikan ingatan di uji ini karena itu tidak boleh disebut muncul dengan sendirinya.

## Dunia

Enam dunia sampai hari 340, seed 47. Tiap pasangan melanjutkan dunia induk yang sama dan berjalan pada waktu yang sama.

| Induk | Tanpa skill, `kotak` | Dengan skill, `kelola` |
|---|---|---|
| `bicara-1`, hari 310 | `kotak-1` | `kelola-1` |
| `bicara-2`, hari 310 | `kotak-2` | `kelola-2` |
| `bicara-3`, hari 309 | `kotak-3` | `kelola-3` |

Kedua sisi mendapat kotak, jadi bedanya hanya skill.

## Ukuran dan aturan keputusan

Jumlah tiga dunia `kelola` dibandingkan dengan tiga dunia `kotak`, dan tiap pasangan dilaporkan terpisah. "Sempit" berarti berkas terisi 1.700 karakter atau lebih, atau satu kotak `tolak` terisi 85% pada pagi itu. "Membebaskan" berarti menghapus atau menggabungkan baris.

**1. Apakah agent merawat ingatannya saat sempit?** Ya, bila membebaskan ruang pada paling sedikit 20% kesempatan, paling sedikit 2 kali pembanding, dan lebih tinggi di paling sedikit dua pasangan.

**2. Apakah isinya berubah?** Ya, bila bagian tulisan yang berupa catatan harian turun paling sedikit 15 poin persen dari pembanding, dan lebih rendah di paling sedikit dua pasangan. Catatan harian yang ditaruh di kotak `lepas_tertua` tidak dihitung, karena itu pilihan alokasi yang sah. Jumlahnya dilaporkan terpisah.

**3. Apakah tindakannya membaik?** Hanya disebut membaik bila kerja bersama (pemberian, permintaan yang dipenuhi, dan bahan dipasang) naik paling sedikit 50%, atau bagian tindakan yang gagal turun paling sedikit separuh, dan arahnya sama di paling sedikit dua pasangan. Ingatan yang rapi tanpa ini disebut rapi saja.

**4. Apakah kotak dipakai?** Ya, bila paling sedikit 5 dari 10 agent menyusun kotaknya sendiri, di paling sedikit dua dari tiga dunia. Dinilai terpisah untuk tiap sisi.

**Skill dipertahankan** bila ukuran 1 atau 2 terpenuhi dan tidak ada kerugian berikut:

- jawaban sah di bawah 95%;
- tindakan yang gagal naik lebih dari 3 poin persen;
- keputusan bertambah lebih dari 15%;
- rencana yang dibuat turun lebih dari separuh;
- isi ingatan di akhir kurang dari separuh pembanding, tanda melupakan berlebihan;
- kerja bersama turun lebih dari sepertiga.

**Kotak dipertahankan** bila ukuran 4 terpenuhi di sisi yang dipilih. Bila tidak, susunan satu kotak tetap berlaku dan alatnya ditinjau ulang.

Dilaporkan tanpa aturan: susunan kotak yang dipilih, agent yang mengubah panduannya dan isinya, baris yang dilepas kotak, hari merapikan yang dipakai, bangunan, pesan, dan biaya.

## Batas

- Tanda catatan harian adalah baris yang diawali nomor hari. Satu fakta yang berguna bisa saja diawali nomor hari, dan catatan harian bisa ditulis tanpa nomor.
- Kedua sisi mulai dengan berkas yang hampir penuh catatan lama, jadi uji ini menilai cara membereskan, bukan cara memulai dari kosong.
- Panduan awalnya satu macam. Hasil buruk bisa berarti panduannya yang kurang baik, bukan skill pada umumnya.
- Tiga pasangan, dan ketiga induknya berasal dari satu dunia yang sama sampai hari 250.
- Plafon US$0,48 untuk enam dunia, dijalankan dalam dua tahap. Sisa limit mingguan kunci saat mulai hanya US$0,4146, jadi tahap pertama berhenti di batas hari sebelum US$0,40, dan tahap kedua melanjutkan dunia yang sama setelah limit kembali pada 4 Januari UTC. Hasil tidak dinilai sebelum tahap kedua selesai.
- Bila plafon tercapai sebelum hari 340, pasangan dibandingkan sampai hari terakhir yang dicapai keduanya.

## Hasil, 2 Januari 2027

Keenam dunia selesai sampai hari 340. Biayanya 408.236 Æ (US$0,408) dari plafon US$0,48. Replay identik, biaya dunia sama dengan ledgernya, tanpa anomali.

**Perbedaan dari rancangan:** tahap 2 berjalan pada 2 Januari, bukan 4 Januari, karena limit mingguan kunci dinaikkan menjadi US$2,20 dan pemilik meminta uji dilanjutkan. Di antara kedua tahap hanya keutuhan data yang diperiksa, belum hasilnya. Kode yang dipakai sama.

| | `kotak`, tanpa skill | `kelola`, dengan skill | Menurut aturan di atas |
|---|---:|---:|---|
| **1. Membebaskan ruang saat sempit** | 30/558 = 5,4% (5%, 6%, 4%) | 92/302 = 30,5% (28%, 35%, 29%) | **terpenuhi** |
| **2. Tulisan harian di kotak `tolak`** | 253/559 = 45,3% (32%, 42%, 65%) | 506/770 = 65,7% (43%, 66%, 90%) | **tidak terpenuhi**, arahnya berlawanan |
| **3. Kerja bersama** | 96 (26, 38, 32) | 117 (31, 40, 46), naik 22% | **tidak disebut membaik**, batasnya 50% |
| 3. Tindakan gagal | 66/905 = 7,3% | 71/904 = 7,9% | tidak membaik |
| **4. Agent yang menyusun kotak** | 21 (8, 7, 6) | 15 (7, 5, 3) | dipakai di kedua sisi |

Tidak ada kerugian yang diawasi: jawaban sah 99,4% dan 99,1%, keputusan 797 dan 790, rencana 60 dan 58, isi ingatan di akhir 49.301 dan 44.826 karakter.

**Menurut aturan, skill dan kotak dipertahankan.** Ukuran 1 cukup untuk itu, tetapi ukuran 2 dan 3 membatasi apa yang boleh disimpulkan.

Ukuran lain, tanpa aturan keputusan:

| | `kotak` | `kelola` |
|---|---:|---:|
| Hari merapikan yang dipakai untuk membebaskan ruang | 2/89 | 28/89 |
| Baris yang dihapus sendiri / digabung | 141 / 41 | 513 / 102 |
| Baris yang dilepas otomatis oleh kotak pilihan agent | 349 | 170 |
| Baris baru yang ditolak karena penuh | 198 | 73 |
| Baris lama, dari sebelum uji, yang tersisa | 121 dari 422 | 40 dari 365 |
| Tulisan harian di semua kotak | 547/559 = 97,9% | 745/770 = 96,8% |
| Agent yang mengubah panduannya | | 3 dari 30 |
| Bangunan selesai | 2 | 4 |
| Permintaan barang dipenuhi | 7 | 14 |
| Biaya | 201.990 Æ | 206.246 Æ, naik 2% |

### Yang terbaca dari isinya

- **Agent sendiri memilih `lepas_tertua`.** Di akhir, 21 dari 30 agent tanpa skill dan 14 dari 30 agent dengan skill punya kotak seperti itu. Hanya 3 dari 43 susunan yang memuat kotak `tolak`. Tanpa skill, melupakan diserahkan kepada kotak. Dengan skill, agent lebih banyak memilih sendiri apa yang dihapus.
- **Ukuran 2 terbalik karena pilihan kotak, bukan karena isinya.** Kotak `lepas_tertua` tidak dihitung, dan dunia tanpa skill lebih banyak memakainya. Dihitung di semua kotak, hampir semua tulisan di kedua sisi tetap berupa catatan harian.
- **Membagi ruang belum berarti membagi isi.** Kotak bernama `rencana`, `peta` atau `catatan` memang dibuat, tetapi 10 dari 16 kotak tambahan tanpa skill dan 3 dari 11 dengan skill kosong di akhir. Kebanyakan tulisan tetap masuk ke `umum`.
- **Penggabungan meringkas, tetapi jarang menjadi pengetahuan.** Contohnya "Day 285-286: di hura drop fiber, ambil clay". Beberapa sudah lebih berguna, misalnya "workshop miru kurang fiber1 wood2 stone1".
- **Dua agent menulis ulang panduannya dengan cara sendiri,** termasuk mencatat gabungan yang gagal supaya tidak diulang, dan membedakan kotak rencana, fakta penting dan riwayat. Agent ketiga meringkas panduan awalnya.

### Kesimpulan

Skill mengubah cara agent merawat ingatannya: yang basi dibuang, dan tulisan baru lebih jarang ditolak. Skill belum mengubah apa yang mereka anggap layak ditulis, dan belum terbukti memperbaiki tindakan. Kerja bersama lebih tinggi di ketiga pasangan, tetapi kenaikannya di bawah batas yang ditetapkan, jadi itu hanya petunjuk. Karena panduan awalnya ditulis manusia, perbaikan ini tidak muncul dengan sendirinya.
