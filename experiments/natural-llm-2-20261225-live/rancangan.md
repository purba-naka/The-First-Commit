# Uji kedua Natural dengan LLM

Ditulis dan di-commit sebelum permintaan pertama dikirim. Lanjutan dari [uji pertama](../natural-llm-20261225-live/hasil.md), yang menemukan bahwa seluruh percobaan `set_plan` gagal.

## Yang berubah

Prompt `alam-id-2` berbeda dari `alam-id-1` hanya pada tiga tempat:

- `set_plan` menjelaskan bahwa tiap langkah adalah objek, dan menyebut lima jenis yang boleh.
- `take` menyebut bahwa tindakan itu gagal bila `room_left` nol.
- Pengamatan memuat `room_left`, sisa ruang bawaan.

Tidak ada contoh pilihan, tujuan atau rencana di prompt.

## Dunia

| Nama | Seed | Urutan daftar tindakan | Hari | Batas |
|---|---:|---|---:|---|
| A | 43 | Baku | 5 | 50.000 Æ, 50 panggilan |
| B | 44 | Baku | 5 | 50.000 Æ, 50 panggilan |
| C | 43 | Terbalik | 5 | 50.000 Æ, 50 panggilan |

Model `deepseek-v4.1-flash-1214` untuk semua individu. Total paling banyak 150 permintaan, tanpa pengulangan. Seed 43 dan 44 belum pernah dipakai saat menyusun prompt ini.

## Ambang

| Ukuran | Lulus bila |
|---|---|
| Jawaban sah, tiga dunia digabung | Minimal 90% |
| `set_plan` sah | Minimal 80%, dengan sedikitnya 5 percobaan. Kurang dari 5 berarti belum bisa disimpulkan |
| Jenis tindakan lain dengan sedikitnya 5 percobaan | Masing-masing minimal 80% |
| `take` gagal karena bawaan penuh | Paling banyak 5% dari `take` yang dijalankan. Pada uji pertama 4 dari 23 |
| Biaya dan replay | Ledger bersih, total sama dengan perubahan saldo, replay identik |

## Yang hanya digambarkan

- Sebaran jenis tindakan, tujuan, catatan, pesan dan perpindahan di tiap dunia.
- Perbedaan A dan C pada hari 1, saat pengamatan keduanya sama. Model bisa menjawab berbeda untuk permintaan yang sama, dan tidak ada run ulangan sebagai pembanding. Karena itu perbedaan ini hanya petunjuk, bukan bukti pengaruh urutan.

Tidak ada perilaku yang dianggap benar atau salah. Bila uji ini gagal, prompt tidak diubah lagi dalam sesi yang sama.
