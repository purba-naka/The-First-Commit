# Observasi pertama Natural selama 30 hari

Ditulis dan di-commit sebelum permintaan pertama dikirim. Tiga uji pendek sebelumnya memperbaiki alat. Yang ini mengamati, jadi prompt, aturan dan kode tidak diubah selama dunia berjalan.

## Pertanyaan

Apa yang dipilih individu ketika mereka punya waktu, pengalaman, lingkungan terbatas, biaya berpikir, dan kebebasan untuk tidak bertindak?

## Dunia

| Hal | Nilai |
|---|---|
| Aturan dan prompt | `natural-3`, `alam-id-4`. Pesan 240 karakter, tanda 160, tujuan dan catatan 320 |
| Seed, lama, populasi | 46, 30 hari, 10 individu. Seed 46 belum pernah dipakai di Natural |
| Model | `deepseek-v4.1-flash-1214` untuk semua individu |
| Urutan daftar tindakan | Diundi per individu per hari |
| Batas keras | 50.000 Æ ($0,05) dan 300 panggilan. Setiap individu mendapat 5.000 Æ |

## Jadwal

Jatah kehidupan dilepas 20.000 Æ per 24 jam nyata. Dunia maju satu hari simulasi hanya bila jatah yang bisa dipakai minimal 2.500 Æ. Bila kurang, dunia menunggu di antara dua hari. Dengan begitu jatah harian nyata tidak pernah tampak sebagai pilihan atau kendala individu. Dunia bisa selesai dalam dua atau tiga hari nyata.

## Kapan dihentikan

- Provider meminta berhenti, versi model berubah, atau ledger tidak bersih.
- Setelah hari 5, jawaban sah di bawah 80%.

Penolakan atau filter menutup keputusan itu saja dan tidak menghentikan dunia.

## Syarat supaya hasilnya layak dibaca

| Ukuran | Syarat |
|---|---|
| Jawaban sah | Minimal 90% dari permintaan yang dijawab |
| Kesempatan tertunda karena jatah individu | Paling banyak 5%. Bila lebih, hari-hari sesudahnya dibaca terpisah |
| Jejak, biaya, replay | Setiap permintaan tercatat, total sama dengan perubahan saldo, replay identik |

## Yang dilaporkan

Ditentukan sekarang supaya tidak memilih cerita yang menarik sesudahnya.

1. Jenis tindakan per sepuluh hari, per individu, dengan penyebutnya.
2. Tujuan: berapa yang dibuat, direvisi, ditunda, selesai dan ditinggalkan, serta individu yang tidak pernah punya tujuan.
3. Hubungan: pesan yang dibalas, pasangan yang saling mengirim, dan lama percakapan.
4. Kesepakatan yang disebut dalam pesan, dan apakah tindakan yang disebut benar-benar terjadi pada tiga hari berikutnya.
5. Barang yang ditaruh satu individu lalu diambil individu lain di tempat yang sama. Unit barang tidak punya identitas, jadi ini hanya kemungkinan.
6. Perpindahan, tidur, dan memilih diam.
7. Hari audit yang diundi dari seed, ditelusuri lengkap apa pun isinya.

Mengambil atau menaruh barang di tempat penuh dilaporkan sebagai kejadian, bukan kegagalan uji.

## Batas penafsiran

Ini satu dunia dengan satu model. Pada uji ketiga, lima dari sepuluh permintaan yang sama persis menghasilkan jenis tindakan berbeda, jadi jalannya dunia ini hanya satu dari banyak kemungkinan. Pola yang muncul adalah bahan hipotesis, bukan bukti kecenderungan. Motif tidak direkam dan tidak disimpulkan.
