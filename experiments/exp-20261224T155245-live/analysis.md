# Analisis · Harga sebuah rencana

Pelengkap [decision.md](decision.md), yang dibuat otomatis. Tiga puluh run, 3.897 panggilan ke `deepseek-v4.1-flash-1214`, 24 Desember 2026.

## Jawaban singkat

- **Merencanakan lebih hemat daripada bertanya tiap hari.** C memakai biaya 49–57% lebih sedikit daripada B. Hipotesis awal didukung pada kedua skenario.
- **LLM tidak mengalahkan aturan tetap.** Selisih median skor terhadap A hanya +1 (B) dan −1 (C) pada `ketat`, lalu −6 (B) dan −3 (C) pada `geser`.
- **Rumah terburuk lebih tertinggal dengan LLM.** Pada 19 dari 20 perbandingan berpasangan, rumah terburuk kehilangan 1 sampai 4 hari lebih banyak daripada dengan aturan tetap.
- **Sebagian hasil ini berasal dari prompt.** Eksperimen ini menguji model bersama prompt `pasar-id-1`, bukan batas kemampuan model.

## Mengapa LLM mirip aturan tetap

Contoh JSON di prompt berisi jual 2, beli 1, harga 1, berlaku 5 hari. Isi perdagangannya sama dengan kebijakan pembanding.

| Yang diukur | Hasil |
|---|---|
| Rencana baru dengan masa berlaku 5 hari, persis contoh | 63% dari 1.747 |
| Rencana baru dengan angka jual, beli, dan harga persis contoh | 37% |
| Pembeli air yang hanya membeli 1 per hari sebelum krisis | 83–100% per kelompok |

Akibatnya cadangan tidak terbentuk. Saat krisis mulai, lima rumah pembeli air menyimpan median 10–13 unit dari kapasitas 25, sementara sekitar 50 unit air per run terbuang di gudang produsen. Setelah krisis terasa, 40–50% rencana baru pembeli air menaikkan pesanan, tetapi air sudah tidak cukup. Semua kekurangan jatuh pada produsen pangan.

Sebagai pembanding, kebijakan penimbun buatan tangan memperoleh 295–299 pada `ketat` dengan aturan pasar yang sama. Ruang perbaikannya ada, sekitar 10–14 hari kebutuhan.

## Keputusan

1. Pertahankan aturan tetap untuk aktivitas rutin, sesuai titik keputusan pertama di [MASTER_PLAN](../../docs/MASTER_PLAN.md).
2. Pakai jadwal C bila LLM dipanggil. Bertanya tiap hari menggandakan biaya tanpa manfaat yang konsisten.
3. Jangan membeli model premium untuk masalah ini dulu. Penyebab yang paling mungkin adalah instruksi, bukan kemampuan model. Uji prompt tanpa angka contoh lebih dahulu.

## Koreksi setelah uji lanjutan

Dugaan bahwa angka contoh adalah penyebab utama ternyata lemah. Prompt `pasar-id-2` tanpa angka contoh memang mengubah gaya jawaban. Masa berlaku 5 hari tidak lagi dipilih, dan tawaran beli lebih beragam. Namun keberhasilan pada 40 situasi krisis hanya naik dari 78% menjadi 80%. Rinciannya ada di [catatan fase 05](../../docs/phases/05-routing.md).

## Keterandalan data

- Biaya di ledger 91.796 Æ, sama persis dengan penurunan saldo CosmosIn $0,091796.
- Seluruh 30 run cocok saat diputar ulang tanpa jaringan. Tidak ada penolakan atau gangguan teknis. Satu jawaban tidak sah.
- Cache prompt menanggung 74% token masuk. Biaya nyata rata-rata 24 Æ per panggilan, lebih murah daripada perkiraan 40 Æ. Penghematan C terhadap B lebih kecil daripada selisih jumlah panggilannya karena B sering menjawab `keep_plan`, yang jauh lebih pendek daripada rencana baru.

## Batas kesimpulan

Lima seed per skenario hanya eksplorasi. Seed hanya mengubah urutan pemecah seri di pasar, jadi kelima run tidak sepenuhnya independen. Keluaran model juga bervariasi antar panggilan. Satu model, satu prompt, dan satu jenis krisis tidak mewakili yang lain.
