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
