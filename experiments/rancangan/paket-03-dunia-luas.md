# Rancangan Paket 03: dunia luas dan barang yang berguna

Disusun 31 Desember 2026. Arahnya dipilih pemilik: peta luas dan kegunaan barang sekaligus, memakai Luna, dan dunia percobaan sekarang dihentikan setelah yang baru siap. **Disetujui pemilik dan selesai dikerjakan** di cabang lokal `dunia-luas`, commit `2a58e62`.

Beda dari rancangan di bawah: menaruh barang tidak pernah gagal karena lokasi penuh pada varian `guna` dan `luas-guna`, supaya tas penuh tidak bisa menjebak agent di seberang air. Rakit tidak ada pada varian `guna`, karena peta lama tidak punya jalur air.

## Pertanyaan

Bila dunia menyimpan hal yang belum diketahui dan barang punya kegunaan, apakah agent terus menjelajah, dan apakah pesannya mulai berisi?

Tidak menjelajah tetap hasil yang sah. Agent tidak diberi misi, hadiah, atau ajakan menjelajah.

## Kenapa perlu

Dunia Luna kedua, hari 1–36:

| Bukti | Angka |
|---|---|
| Gerakan yang gagal | 0 dari 131 |
| Semua lokasi sudah dilihat semua agent | paling lambat hari 16 |
| Pindah ke lokasi yang sudah dikenal | 91 dari 131 |
| Tas penuh, hari 11–36 | 256 dari 260 pengamatan |
| Barang terpakai | 0 |
| Pesan yang menyatakan butuh barang | 0 dari 33 |

Jadi gerakannya tidak dibatasi aturan. Yang habis adalah hal baru dan alasan untuk pergi.

Simulasi tanpa model, dengan laju pindah Luna (36% hari) dan tidak langsung berbalik arah:

| Peta | Hari semua lokasi terlihat, nilai tengah |
|---|---:|
| 5 lokasi melingkar | 11 (kenyataan pada Luna: 7–16) |
| 10 lokasi bercabang | 31 |
| 12 lokasi, dua di antaranya di seberang air | 51 |

Peta yang lebih luas menunda kejenuhan, tetapi tidak menghilangkannya. Karena itu barangnya juga perlu berguna dan tidak merata.

Rujukan: [LLM Think Too Fast To Explore Effectively, NeurIPS 2025](https://proceedings.neurips.cc/paper_files/paper/2025/file/945c4b5d6daf5294befbc5b7c275c300-Paper-Conference.pdf). Kebanyakan LLM yang diuji menjelajah karena ketidakpastian, dan jarang karena sesuatu membuka kemungkinan baru. Permainannya berbeda, jadi ini petunjuk saja.

## Dua sakelar

| Varian | Peta luas | Barang berguna |
|---|---|---|
| `luas` | ya | tidak |
| `guna` | tidak | ya |
| `luas-guna` | ya | ya |

Dunia pertama memakai `luas-guna`. Dua varian lain disiapkan supaya pengaruh masing-masing bisa dipisahkan nanti. Bawaan penjaga tidak berubah.

## Sakelar 1: peta luas

- 12 lokasi bercabang, dengan nama netral yang tidak menunjukkan urutan atau jumlah.
- Prompt hanya mengatakan lokasi saling tersambung. Jumlah, isi dan bentuk peta tidak disebut.
- `move` memakai nama lokasi tetangga, bukan arah.
- Sepuluh agent mulai di lima lokasi yang berdekatan, dua per lokasi, seperti sekarang.
- Dua jalur kering memakai satu air. Dua jalur terhalang air dan butuh rakit. Pada varian `luas` keduanya terbuka tanpa rakit.
- `observe` memperlihatkan isi lokasi tetangga hari itu. Sekarang tindakan ini tidak memberi apa pun.
- `places_you_know`: daftar otomatis berisi lokasi yang pernah dilihat sendiri, hari terakhir dilihat, dan isinya saat itu. Isinya bisa sudah usang, dan itu dikatakan apa adanya.

```text
vosa ~~kering~~ dako -- miru -- selo -- tavi ~~kering~~ hura -- keti -- vosa
                        |       |                        |
                       neru -- pola -- gimo             (air)
                               (gimo -- selo)            |
                                gimo ==air== osta ---- lumi
```

## Sakelar 2: barang berguna

| Barang dasar | Tumbuh satu unit tiap | Ditemukan di |
|---|---|---|
| water | 1 hari | banyak lokasi |
| fiber | 2 hari | banyak lokasi |
| wood | 4 hari | sekitar separuh lokasi |
| clay | 6 hari | tiga lokasi jauh |
| stone | 10 hari | tiga lokasi jauh |

Tindakan baru `combine`: menggabungkan dua barang yang dibawa.

| Gabungan | Hasil | Akibat selama dibawa |
|---|---|---|
| fiber + fiber | basket | bisa membawa 7 unit, bukan 4 |
| wood + fiber | raft | bisa melewati jalur air |
| clay + water | jar | jalur kering tidak memakai air |
| wood + stone | tool | `take` mengambil dua unit |

- **Prompt tidak menyebutkan resepnya.** Ia hanya mengatakan sebagian gabungan menghasilkan sesuatu. Gabungan yang tidak menghasilkan apa-apa tidak menghabiskan barang.
- Agent melihat daftar gabungan yang pernah ia coba sendiri. Agent lain hanya tahu bila diberi tahu lewat pesan atau tanda.
- Alat memakan satu tempat di tas dan aus setelah 30 hari, supaya kebutuhan bahan tidak berhenti.
- Tidak ada lapar, haus, sakit atau kematian. Tidak memakai barang tidak dihukum.

Pada varian `guna`, peta lama tetap dipakai, dan wood, clay serta stone ditaruh di lima lokasi itu.

## Yang sengaja tidak diubah

- Rencana bertahan (`natural-6`), pesan, tujuan, catatan, tidur, energi, satu keputusan per hari, seed 47.
- Memberi barang langsung antar-agent. Itu dunia berikutnya, bila barang terbukti dicari.

## Jebakan

1. Dunia lama harus tetap terulang identik. Jenis barang, kapasitas, daftar lokasi, dan urutan undian pelapukan harus per versi aturan.
2. Field baru pada pengamatan dan tas tidak ditulis di event lama.
3. Hitungan keseimbangan barang harus memuat bahan yang berubah menjadi alat dan alat yang aus.
4. `move` lama memakai arah, yang baru memakai nama. Bentuk lama harus tetap ditolak atau diterima dengan alasan yang sama seperti dulu.
5. Permintaan terbesar bertambah karena `places_you_know`. Daftarnya paling banyak 12 baris.
6. Agent tidak boleh menerima nama lokasi yang belum ia lihat atau dengar, juga lewat pesan galat.

## Uji penerimaan

1. Prompt semua versi lama sama byte demi byte, dan semua dunia yang tersimpan terulang identik.
2. Setiap lokasi bisa dicapai pada setiap varian. Tidak ada agent yang bisa terjebak selamanya, termasuk saat rakit aus di seberang air.
3. Setiap resep, setiap pasangan yang bukan resep, dan bahan yang kurang.
4. Alat aus tepat pada harinya, termasuk saat agent tidur dan saat isi tas melebihi batas lama.
5. Tidak ada kebocoran peta atau resep di prompt, pengamatan, dan alasan kegagalan.
6. Keseimbangan barang di dunia acak 60 hari dengan beberapa seed, pada ketiga varian.
7. Berhenti dan lanjut di setiap fase sama dengan jalan tanpa henti.
8. Kerusakan yang disisipkan ke aturan baru tertangkap tes.
9. Regresi penuh, lalu uji pendek Luna sebelum dunia dimulai.

Untuk nomor 2: `osta` dan `lumi` punya wood dan fiber, jadi rakit baru selalu bisa dibuat di sana. Bila tas penuh, agent bisa menaruh barang atau menunggu ruang. Tes harus membuktikannya, bukan menganggapnya.

## Ukuran, ditetapkan sebelum dunia dimulai

Dibandingkan dengan dunia Luna kedua pada hari yang sama:

- Lokasi berbeda yang dilihat per agent, dan hari terakhir ada lokasi baru.
- Bagian perpindahan menuju lokasi yang belum pernah dilihat.
- Hari diam: `no_op` dan `observe`. `observe` dihitung terpisah karena artinya berubah.
- Gabungan yang dicoba, resep yang ditemukan, dan alat yang dipakai untuk akibatnya.
- Pesan yang memuat permintaan, lokasi, atau resep, dibaca manual.
- Jawaban sah, biaya per keputusan, dan ukuran permintaan.

Batas pembacaan: satu dunia melawan satu dunia, dan dua sakelar menyala bersama. Bila hasilnya berubah, sebabnya belum bisa ditunjuk sampai `luas` dan `guna` dijalankan terpisah.

## Biaya

Batasnya sama dengan sekarang: 3 juta token dan batas run US$6. Pada tarif Luna sejauh ini, 3 juta token kira-kira US$0,40. Permintaan akan lebih panjang, jadi dunia mungkin berhenti lebih awal dari sekitar hari 200. Angka pastinya diukur pada uji pendek.

## Urutan kerja

1. Persetujuan isi rancangan ini.
2. Tes pengunci perilaku lama, lalu aturan, prompt dan alat pengamat di cabang lokal.
3. Uji penerimaan dan uji pendek Luna.
4. Dunia sekarang dihentikan, disalin dan diarsipkan utuh, lalu laporannya dibuat.
5. Dunia `luas-guna` dimulai dari hari 0.

Pilot tidak disentuh pada langkah mana pun.
