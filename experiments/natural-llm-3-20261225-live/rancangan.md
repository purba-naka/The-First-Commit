# Uji ketiga Natural dengan LLM

Ditulis dan di-commit sebelum permintaan pertama dikirim. Lanjutan dari [uji kedua](../natural-llm-2-20261225-live/hasil.md), yang gagal pada dua ambang.

## Yang berubah sejak uji kedua

- **Aturan `natural-2`**: tujuan dan catatan boleh sampai 320 karakter. Pesan dan tanda tetap 160.
- **Prompt `alam-id-3`**: menyebut kedua batas itu, dan menyebut bahwa `drop` gagal bila stok lokasi sudah sama dengan kapasitasnya.
- **Urutan daftar tindakan** diundi per individu per hari dari seed, dan dicatat di setiap keputusan.
- Saldo setelah tagihan terlambat, dan pesan saat provider membatasi laju, sudah diperbaiki.

Tidak ada contoh pilihan, tujuan atau rencana di prompt.

## Dunia

Dua run, D1 dan D2, dengan pengaturan yang sama persis: seed 45, 5 hari, 10 individu, `deepseek-v4.1-flash-1214`. Seed 45 belum pernah dipakai di Natural. Batas masing-masing 20.000 Æ ($0,02) dan 50 panggilan, tanpa pengulangan.

**Jadwal.** Pool harian yang bisa dipakai saat rancangan ini ditulis 8.794 Æ, dan jatah berikutnya dilepas pukul 15.38 UTC. Urutan yang diundi bisa mengurangi diskon cache, sehingga satu dunia diperkirakan memakan paling banyak sekitar 5.700 Æ. D1 dijalankan lebih dulu. D2 langsung menyusul hanya bila sisa pool cukup untuk 50 kali biaya rata-rata D1 ditambah 700 Æ. Bila tidak, D2 menunggu pelepasan berikutnya. Jarak waktu ini dicatat di hasil, karena provider bisa berubah di antaranya.

## Ambang

| Ukuran, D1 dan D2 digabung | Lulus bila |
|---|---|
| Jawaban sah | Minimal 90% |
| `set_plan` sah | Minimal 80% dari sedikitnya 5 percobaan. Kurang dari 5 berarti belum bisa disimpulkan |
| Jenis tindakan lain dengan sedikitnya 5 percobaan | Masing-masing minimal 80% |
| Jawaban gagal karena teks terlalu panjang | Paling banyak 2%. Pada uji kedua 9,2% |
| `take` gagal karena bawaan penuh | Paling banyak 5% dari `take` yang dijalankan. Pada uji kedua 6,6% |
| `drop` gagal atau kalah karena lokasi penuh | Paling banyak 40% dari sedikitnya 5 `drop`. Pada uji kedua 80% |
| Biaya dan replay | Ledger bersih, total sama dengan perubahan saldo, replay identik |

## Pengukuran tanpa ambang lulus

**Perubahan jawaban sendiri.** Pada hari 1, sepuluh permintaan D1 dan D2 sama persis sampai ke byte. Dihitung berapa pasangan yang memilih jenis tindakan berbeda. Hari berikutnya hanya dibandingkan bila sidik permintaannya masih sama. Sepuluh pasangan hanya memberi gambaran kasar.

**Pengaruh posisi.** Posisi tindakan yang dicoba di daftar dinomori 0 sampai 9. Karena urutan diundi merata, rata-ratanya harus mendekati 4,5 bila posisi tidak berpengaruh, apa pun jenis tindakan yang disukai model. Selisih lebih dari 0,6 dianggap petunjuk pengaruh posisi. Jawaban tidak sah yang jenis tindakannya terbaca ikut dihitung.

Sebaran tindakan, tujuan, catatan, pesan dan perpindahan hanya digambarkan. Tidak ada perilaku yang dianggap benar atau salah. Bila uji ini gagal, prompt dan aturan tidak diubah lagi dalam sesi yang sama.
