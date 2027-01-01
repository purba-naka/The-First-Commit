# Apakah pemeriksa langkah dan sisa ruang teman mengurangi kegagalan yang tersisa?

Ditulis sebelum dunia dijalankan, 2 Januari 2027. Lanjutan dari [uji coretan](../coretan-di-dunia/README.md).

## Yang diubah

Varian `pemeriksa` (`natural-16`) sama dengan `coretan`, ditambah dua hal. Masing-masing menyasar jenis kegagalan yang berbeda, jadi pengaruhnya bisa dibaca terpisah walaupun dijalankan bersama.

| Tambahan | Kegagalan yang disasar | Di tiga dunia coretan |
|---|---|---:|
| Langkah rencana yang pasti gagal tidak langsung dijalankan. Agent ditanya, dan `plan_check` memuat sebabnya | langkah rencana yang gagal | 24 |
| Sisa ruang bawaan teman terlihat di `present` | memberi kepada yang tasnya penuh | 28 |

Pada data lama, peringatan seperti ini untuk langkah yang dijalankan pagi itu tepat 143 dari 143 kali, dan melewatkan 21 kegagalan.

## Dunia

`pemeriksa-1`, `pemeriksa-2` dan `pemeriksa-3` melanjutkan `bersama-1` dari hari 250 sampai hari 280, seed 47. Pembandingnya `coretan-1` sampai `coretan-3`, yang hasilnya sudah diketahui: 10,1%, 6,0% dan 11,8% tindakan gagal.

## Ukuran dan aturan keputusan

Jumlah dari tiga dunia, dibandingkan dengan jumlah tiga pembanding:

- **Langkah rencana yang gagal**, sebelumnya 24 dari 167. Tambahan pertama dipakai bila bagiannya turun paling sedikit separuh.
- **Memberi yang gagal karena penerima penuh**, sebelumnya 28 dari 47 percobaan memberi. Tambahan kedua dipakai bila bagiannya turun paling sedikit separuh.
- **Bagian seluruh tindakan yang gagal**, per dunia, sebagai ukuran umum.

Jawaban sah harus tetap 95% ke atas. Yang dilaporkan sebagai kerugian: keputusan bertambah lebih dari 15%, rencana yang dibuat turun lebih dari separuh, atau pemberian yang berhasil berkurang.

## Batas

- Pembandingnya berjalan pada waktu lain, jadi biaya tidak bisa dibandingkan dengan teliti.
- Tiga dunia per sisi, dengan masa lalu yang sama.
- Plafon US$0,18 untuk tiga dunia.

## Hasil, 2 Januari 2027

Ketiga dunia selesai di VPS pukul 00.54 WIB. Biayanya 128.471 Æ (US$0,128). Replay identik, dan biaya dunia sama dengan ledgernya.

| | Coretan, 3 dunia | Pemeriksa, 3 dunia | Menurut aturan di atas |
|---|---:|---:|---|
| **Langkah rencana yang gagal** | 24/167 = 14,4% | 1/150 = 0,7% | dipakai |
| **Memberi yang gagal karena penerima penuh** | 28/47 = 59,6% | 11/47 = 23,4% | dipakai |
| Seluruh tindakan yang gagal | 83/891 = 9,3% | 63/888 = 7,1% | |
| per dunia | 10,1%, 6,0%, 11,8% | 7,1%, 7,8%, 6,4% | saling tumpang tindih |
| Jawaban sah | 99,1% | 99,5% | di atas 95% |
| Keputusan | 767 | 781 | bertambah 1,8%, batasnya 15% |
| Rencana dibuat | 49 | 43 | tidak turun lebih dari separuh |
| Pemberian berhasil | 17 | 32 | tidak berkurang |

Sesudah 39 peringatan, agent paling sering membatalkan rencananya (20), menaruh barang (10) atau mengambil yang lain (6).

Ukuran lain, tanpa aturan keputusan yang ditetapkan sebelumnya, jadi hanya petunjuk:

| | Coretan | Pemeriksa |
|---|---:|---:|
| Pesan | 16, 8, 2 | 4, 0, 3 |
| Permintaan barang, dipenuhi | 28, 5 | 11, 3 |
| Pasangan yang saling memberi dua arah | 0, 0, 3 | 1, 4, 2 |
| Gabungan baru yang dicoba | 11 | 3 |
| Isi `AKU.md` / berkas topik di akhir, karakter | 2.527 / 27.592 | 1.321 / 29.658 |
| Berkas topik dibuka | 1 kali | 2 kali |

- Dari 11 pemberian yang masih gagal, 10 terjadi saat penerima terlihat punya satu ruang. Ruang itu terisi lebih dulu pada hari yang sama.
- 62% pilihan agent adalah mengambil atau menaruh barang. Tidak ada bangunan yang selesai selama 30 hari ini, karena bengkel dan kebun masih berdiri sampai hari 286 dan 298.
