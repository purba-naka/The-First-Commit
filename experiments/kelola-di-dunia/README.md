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
