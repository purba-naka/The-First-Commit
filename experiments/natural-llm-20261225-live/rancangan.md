# Uji pertama Natural dengan LLM

Ditulis dan di-commit sebelum permintaan pertama dikirim.

## Pertanyaan

Apakah model memahami skema dunia Natural, dan apakah seluruh jejak serta biayanya bisa ditelusuri? Ini uji kelayakan. Tiga hari dan satu dunia tidak cukup untuk menyimpulkan kecenderungan perilaku.

## Pengaturan

| Hal | Nilai |
|---|---|
| Dunia | `natural-1`, prompt `alam-id-1`, seed 42, 3 hari, 10 individu |
| Model | `deepseek-v4.1-flash-1214` untuk semua individu |
| Batas run | 50.000 Æ ($0,05), 5.000 Æ per individu |
| Batas panggilan | 30, tanpa pengulangan |

## Ambang

| Ukuran | Lulus bila |
|---|---|
| Jawaban sah | Minimal 90% dari permintaan yang dijawab |
| Jejak | Semua permintaan punya catatan isi konteks dan status kirim |
| Biaya | Audit ledger bersih, tanpa dana tertahan yang tidak dijelaskan |
| Replay | Identik, tanpa permintaan baru |

## Yang hanya digambarkan

Jenis tindakan, tujuan, catatan, pesan dan tanda dilaporkan sebagai jumlah. Tidak ada hasil perilaku yang dianggap benar atau salah, termasuk bila semua memilih diam.

Bila ada penolakan atau filter, permintaan itu ditutup dan tidak dikirim ulang. Bila uji gagal, prompt tidak diubah lalu diulang dalam sesi yang sama tanpa persetujuan pemilik.
