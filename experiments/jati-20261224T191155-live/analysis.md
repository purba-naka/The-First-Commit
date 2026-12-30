# Analisis · Apakah jati diri mengubah nasib warga?

Pelengkap [decision.md](decision.md), yang dibuat otomatis. Sepuluh run, 1.528 panggilan ke `deepseek-v4.1-flash-1214`, 24 Desember 2026.

## Jawaban singkat

- **Nasib warga tidak berubah secara konsisten.** Median skor 279 dengan jati diri dan 277 tanpa. Selisih per dunia 0, +1, +10, −11 dan +2.
- **Kebiasaan warga kemungkinan besar berubah.** Mereka menyisakan jauh lebih banyak barang sendiri. Temuan ini baru dicari setelah data terlihat, jadi perlu diuji ulang.
- **Hampir semua memilih jadi orang hati-hati.** Dari 50 teks, 49 memuat hemat, aman, cadangan, atau sejenisnya. Tidak ada yang ingin jadi pemimpin atau penemu. Hanya satu yang menyebut berbagi.

## Putusan otomatis tentang pengaruh tidak dapat dipakai

Hipotesis awal memakai keragaman rencana sebagai ukuran pengaruh. Ukuran itu sudah 99 dari 100 pada kelompok tanpa jati diri karena model terus memilih harga yang berbeda. Kenaikan 10 poin mustahil terjadi. "Tidak berpengaruh" di decision.md berarti ukurannya gagal, bukan pengaruhnya tidak ada.

## Yang berubah menurut pemeriksaan lanjutan

Porsi rencana baru yang menyisakan minimal 4 unit barang jualan sendiri.

| Seed | Tanpa jati diri | Dengan jati diri |
|---|---:|---:|
| 42 | 3% | 43% |
| 43 | 8% | 46% |
| 44 | 5% | 33% |
| 45 | 7% | 34% |
| 46 | 8% | 37% |

Arahnya sama di kelima dunia dan sesuai dengan isi teks, misalnya "selalu sisakan cadangan untuk hari esok". Yang disimpan adalah barang yang mereka produksi sendiri. Cadangan barang yang harus mereka beli tidak bertambah secara konsisten, jadi krisis tetap memukul mereka.

## Temuan sampingan tentang prompt

Kedua kelompok berada di bawah aturan tetap (285) dan di bawah LLM dengan prompt `pasar-id-1` (284) pada skenario yang sama. Tanpa contoh angka, median harga jual naik dari 1 menjadi 3 sampai 9. Pesanan beli yang gagal sebelum krisis naik dari 0% menjadi 2 sampai 23%. Contoh angka yang dulu ditiru ternyata juga membuat semua warga sepakat soal harga.

Uji satu keputusan di [fase 05](../../docs/phases/05-routing.md) tidak dapat melihat dampak ini karena warga lain tetap memakai harga lama. Prompt `pasar-id-4` juga berbeda dalam hal lain, jadi penyebabnya belum terisolasi.

## Keterandalan data

- Biaya 54.841 Æ, sama persis dengan penurunan saldo $0,054841.
- Kesepuluh run cocok saat diputar ulang. Tidak ada penolakan. Lima gangguan teknis dan satu jawaban tidak sah.
- Lima dunia dengan satu model hanya eksplorasi. Jati diri ditulis sekali pada hari 1 dan belum pernah direvisi atau diwariskan dalam uji ini.
