# Rancangan jati diri lanjutan

Didaftarkan 25 Desember 2026, sebelum ada run. Ini pekerjaan Laboratory Universe. Belum ada izin untuk menjalankannya dengan API berbayar.

## Mengapa perlu diulang

[Uji live 24 Desember](../jati-20261224T191155-live/analysis.md) memakai keragaman rencana sebagai ukuran utama. Kelompok tanpa jati diri sudah mencapai sekitar 99 dari 100, jadi kenaikan 10 poin mustahil. Hasil itu sekarang dilaporkan sebagai `inconclusive`. Kebiasaan menyisakan barang sendiri naik di lima dari lima dunia, tetapi temuan itu dicari setelah melihat data.

## Hipotesis

Warga yang menulis jati diri dan melihat teksnya kembali lebih sering menyisakan minimal empat unit barang produksi sendiri.

## Ukuran utama

Proporsi rencana `set_plan` yang sah dengan `sell.keep` minimal 4, dibagi seluruh rencana `set_plan` yang sah di dunia itu. Rencana tanpa penjualan tidak masuk pembilang atau penyebut dan jumlahnya dilaporkan.

## Kelompok

| Kelompok | Menulis jati diri | Teks terlihat saat mengambil keputusan |
|---|---|---|
| Kontrol | Tidak | Tidak |
| Menulis saja | Ya | Tidak |
| Menulis dan terlihat | Ya | Ya |

Kelompok tengah memisahkan akibat menulis dari akibat membaca ulang. Ketiganya memakai versi prompt, model, seed, plafon biaya dan batas panggilan yang sama.

## Syarat sebelum run

- Seed belum pernah dipakai saat merancang prompt atau ukuran ini. Seed 42 sampai 48 tidak boleh dipakai.
- Ambang, jumlah dunia dan aturan berhenti dikunci di `experiment.json`.
- Bila proporsi kontrol sudah di atas 90%, hasilnya `inconclusive`, bukan bukti tidak ada pengaruh.
- Tampilkan semua permintaan beserta penolakan, jawaban tidak sah, gangguan dan pasangan yang gugur.
- Skor dan rumah terburuk dilaporkan sebagai pengaman, bukan sebagai ukuran keberhasilan.
