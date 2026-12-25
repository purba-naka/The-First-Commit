# Hasil uji ketiga Natural dengan LLM

Dua run dengan pengaturan sama persis: seed 45, 5 hari, 10 individu, `deepseek-v4.1-flash-1214`, aturan `natural-2`, prompt `alam-id-3`. [Rancangan](rancangan.md) dikunci di `43d8b14` sebelum pengiriman.

**Uji ini tidak lulus.** Empat dari tujuh ambang gagal.

| Ukuran, D1 dan D2 digabung | Hasil | Ambang | Status |
|---|---|---|---|
| Jawaban sah | 86 dari 92, 93,5% | 90% | Lulus |
| `set_plan` sah | 8 dari 9, 88,9% | 80% | Lulus |
| Jenis lain dengan minimal 5 percobaan | `say` 14/19, 73,7%. `take`, `move`, `drop` dan `observe` 100% | 80% | **Gagal** pada `say` |
| Gagal karena teks terlalu panjang | 5 dari 92, 5,4% | 2% | **Gagal**, uji kedua 9,2% |
| `take` gagal karena bawaan penuh | 2 dari 37, 5,4% | 5% | **Gagal** tipis, uji kedua 6,6% |
| `drop` gagal karena lokasi penuh | 8 dari 9, 88,9% | 40% | **Gagal**, uji kedua 80% |
| Biaya dan replay | 9.519 Æ, sama persis dengan penurunan saldo $0,009519. Replay identik | Cocok | Lulus |

`leave_mark` (2) dan `no_op` (1) dicoba kurang dari 5 kali. Tidak ada `rest`, penolakan, filter atau penundaan jatah.

## Yang beres

- Tidak ada lagi catatan atau tujuan yang ditolak karena panjang. Catatan terpanjang 299 karakter.
- Rencana bekerja. Satu-satunya yang ditolak memuat `say`, jenis yang tidak boleh ada di dalam rencana.
- Perpindahan lebih sering: 14 kali di dua dunia, dibanding 6 kali di tiga dunia pada uji kedua.

## Yang belum beres

- **Pesan terlalu panjang.** Kelima jawaban yang gagal karena panjang adalah pesan, semuanya di D2, dan kebanyakan balasan dalam percakapan yang sedang berjalan. Jadi batas 160 karakter memotong percakapan, bukan tindakan acak.
- **`drop` di lokasi penuh.** Kalimat baru di prompt tidak mengurangi kegagalan ini. Pengamatan sudah memuat stok dan kapasitas. Kegagalan fisik seperti ini sah di dunia dan terekam sebagai kejadian, tetapi menunjukkan model kurang memeriksa keadaan sebelum bertindak.

## Seberapa sering jawaban berubah sendiri

Pada hari 1, sepuluh permintaan di D1 dan D2 sama persis sampai ke byte.

- 5 dari 10 menghasilkan jenis tindakan yang berbeda.
- 9 dari 10 menghasilkan tindakan yang tidak sama persis, termasuk isi teks dan parameternya.

Setelah hari 1 tidak ada lagi permintaan yang identik, karena catatan dan tujuan sudah berbeda. Dari titik awal yang sama, kedua dunia berjalan ke arah berbeda. Seed dunia mengunci lingkungan dan undian, tetapi tidak mengunci jawaban model. Replay tetap identik karena membaca rekaman.

## Pengaruh posisi

Rata-rata posisi tindakan yang dicoba 4,59 dari 92 pilihan, sedangkan harapannya 4,50 dengan galat baku 0,30. Tidak ada petunjuk bahwa posisi di daftar ikut menentukan pilihan.

Ini melemahkan dugaan dari uji kedua. Perbedaan antara urutan baku dan terbalik di sana bisa berasal dari jawaban model yang memang mudah berubah. Uji ini tidak menutup kemungkinan pengaruh yang kecil.

## Yang terjadi

- Pasangan a06 dan a10 di D2 saling berkirim pesan sepanjang lima hari dan sampai pada kesepakatan bergiliran mengambil air. Tindakan mengikuti kesepakatan itu belum sempat terjadi.
- Setiap dunia punya 7 sampai 8 tujuan pada hari 1. Isinya masih serupa: mengumpulkan barang, menjelajah, mencari mitra. Beberapa menyebut bertahan hidup, walau dunia ini tidak punya ancaman.
- Belum ada barang yang berpindah tangan.

## Biaya

D1 5.395 Æ dan D2 4.124 Æ, rata-rata 103 Æ per permintaan. Pada uji kedua 64 Æ. Urutan yang diundi mengurangi bagian masukan yang mendapat diskon cache: 5% di D1 dan 50% di D2, dibanding sekitar 68% sebelumnya.

D2 dijalankan dua jam setelah D1, sesuai aturan jadwal di rancangan, karena menunggu pelepasan jatah harian.

## Batas

Dua dunia, lima hari, satu seed dan satu model. Kuota alokasi siklus ini tersisa 50.000 Æ. Folder `d1` dan `d2` berisi ID dan status. Teks pribadi tetap di database run yang tidak masuk Git.
