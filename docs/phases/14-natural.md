# 14 · NATURAL · Individu tanpa misi

**The First Commit · Natural Universe, aturan `natural-3`**  
[Master plan](../MASTER_PLAN.md) · [Safeguard](../SAFEGUARDS.md) · [Panduan operasi](../OPERATIONS.md) · [← Fase 13](13-god-mode.md)

## Pertanyaan

**Apa yang dipilih individu ketika punya waktu, pengalaman, lingkungan terbatas, biaya berpikir, dan kebebasan untuk tidak bertindak?**

Pasar Fajar tetap ada sebagai dunia `laboratory`. Dunia `natural` berbagi mesin waktu, jurnal, ledger, gateway dan replay, tetapi tidak berbagi aturan, prompt atau skor.

## Dunia awal

- Lima lokasi `l0` sampai `l4` membentuk cincin. Kapasitas air `[6, 3, 5, 2, 4]`, serat `[4, 2, 5, 3, 6]`. Lokasi mulai penuh dan pulih satu unit per jenis setiap pagi.
- Sepuluh individu `a01` sampai `a10`, dua per lokasi, ditempatkan oleh undian dari seed. Masing-masing membawa satu air dan satu serat, paling banyak empat unit.
- Tidak ada profesi, uang sosial, kelaparan, hadiah, krisis terjadwal atau tujuan awal. Tujuan dan catatan boleh kosong selamanya.

## Satu hari

`open → observe → turns → decide → act → close`

1. Tanda lama hilang, barang titipan menjadi tersedia, sumber daya pulih, yang tidur bangun, pesan sampai.
2. Semua yang bangun mendapat pengamatan beku sebelum siapa pun bertindak.
3. Kesempatan dibuka pada awal run, saat bangun, saat rencana selesai atau gagal, saat tinjauan yang dipilih pemilik, saat permintaan sebelumnya tertunda, atau bila tidak ada rencana.
4. Yang menunggu paling lama didahulukan. Seri diputus undian giliran.
5. Aksi dijalankan dengan undian konflik yang terpisah. Yang kalah tidak kehilangan barang.
6. Hari ditutup dengan satu catatan status per individu, termasuk yang tidur.

## Keputusan desain

| Hal | Keputusan | Alasan |
|---|---|---|
| Keputusan sah saat rencana aktif | Selalu mengakhiri rencana lama, termasuk `no_op` | Satu sumber tindakan per hari. Prompt menyebutkannya |
| Kegagalan permintaan saat rencana aktif | Langkah rencana tetap jalan dan dicatat terpisah | Rencana itu pilihan pemilik yang masih sah |
| Tertunda | `budget_denied`, `rate_limited` dan `unavailable` mempertahankan masa tunggu | Bukan pilihan individu |
| Ditutup | `refused`, `filtered`, `local_block` dan `unknown` tidak pernah dikirim ulang | Sama dengan aturan Lab |
| Sumber tujuan dan catatan | Hanya ID yang pernah masuk permintaan pemilik, termasuk hari ini | Individu tidak bisa merujuk hal yang tidak pernah dilihatnya |
| Batas konteks | 8 tujuan, 10 catatan, 8 kejadian, 5 pesan, 8 tanda. Sisanya tercatat di `left_out` | Biaya terburuk bisa dihitung sebelum mengirim |
| Isi ulang energi | Hanya di dunia `keep`. Setiap siklus biaya 30 hari, semua individu mendapat jatah yang sama dan sisa lama hangus. Dicatat sebagai `energy_refilled` | Ditetapkan pemilik. Dunia bisa hidup terus tanpa hak belanja menumpuk |
| Tagihan terlambat | Selisihnya masuk ke sisa energi tepat sebelum pengamatan berikutnya, sebagai event `energy_corrected` | Prompt dan ledger harus menunjukkan angka yang sama. Replay membaca rekaman, bukan ledger |
| Pesan dianggap terbaca | Hanya setelah ada jawaban, sah atau tidak | Permintaan yang ditolak batas laju, gangguan atau jatah tidak membuat isinya diketahui |
| Teks baru dalam permintaan yang diblokir | Pesan, tanda, tujuan atau catatan yang pertama kali muncul di sana tidak dikirim lagi, dan tercatat di `left_out`. Tujuan dan catatan tetap tersimpan milik individu | Konten yang diblokir tidak boleh diteruskan ke permintaan lain |
| Versi prompt | `alam-id-4` bawaan. Versi 1 sampai 3 tetap tersedia lewat `--prompt`, dan run yang dilanjutkan memakai versi asalnya | Versi 1 tidak menjelaskan bentuk langkah rencana. Versi 2 tidak menyebut bahwa `drop` gagal bila lokasi penuh |
| Batas teks | Tanda 160 karakter, pesan 240, tujuan dan catatan 320. `natural-2` memakai 160 untuk pesan, `natural-1` memakai 160 untuk semuanya | Batas pendek membuang keputusan yang isinya sah |
| Urutan daftar tindakan | Diundi per individu per hari dari seed dan dicatat di setiap keputusan. Versi lama memakai urutan tetap | Posisi di daftar tidak boleh terus menguntungkan tindakan yang sama |
| Pengamat | Membaca database baca-saja setelah hari di-commit | Kegagalannya tidak bisa menyentuh dunia |
| Versi model berubah di tengah run | Jawaban dibuang dan pengiriman berhenti | Satu model tetap untuk seluruh populasi |

## Pembuktian

| Klaim | Tes |
|---|---|
| Stok seimbang, konflik, pesan dan tidur tepat waktu | `tests/test_natural_world.py` |
| Tujuan boleh kosong, revisi berurutan, milik sendiri | `tests/test_psyche.py` |
| Pengamat tidak mengubah payload, urutan, biaya atau state | `tests/test_natural_observer.py` |
| 12 + 18 hari sama dengan 30, kerusakan terdeteksi | `tests/test_natural_replay.py` |
| Opsi silang ditolak, dua dunia tidak bocor | `tests/test_world_profiles.py` |
| Wheel jalan di luar repo | `tests/test_package.py` |

Hasil lengkap ada di [berkas verifikasi](../../experiments/natural-20261225-fixture/verification.md).

## Batas saat ini

- Pilihan pada demo dibuat generator sintetis, jadi tidak mengatakan apa pun tentang perilaku model.
- Tiga uji LLM pendek sudah dijalankan: [pertama](../../experiments/natural-llm-20261225-live/hasil.md), [kedua](../../experiments/natural-llm-2-20261225-live/hasil.md) dan [ketiga](../../experiments/natural-llm-3-20261225-live/hasil.md). Uji ketiga gagal pada empat ambang, terutama karena pesan melebihi 160 karakter dan `drop` di lokasi penuh.
- [Observasi 30 hari](../../experiments/natural-observasi-30-live/hasil.md) dengan `natural-3` dan `alam-id-4`: biaya dan replay cocok, tetapi jawaban sah 88,2% dan 12,1% kesempatan tertunda karena energi individu habis mulai hari 25. Sejak hari 7, setiap pagi semua lokasi penuh.
- Sesudah observasi itu ditambahkan dua perubahan sebagai varian terpisah: `natural-5` (satu unit barang lama di satu lokasi dan jenis yang diundi hilang setiap pagi) dan panduan panjang teks `alam-id-7`. Perbandingan offline dengan individu tiruan, 10 seed dan 30 hari: ruang kosong pada pagi hari naik dari 7% menjadi 100% hari, dan kesempatan fisik menaruh barang dari 2,5% menjadi 17,3%. Ini tidak mengatakan apa pun tentang perilaku LLM.
- Analisis bayangan pada 27 jawaban terlalu panjang di observasi: 14 hanya gagal karena catatan, dan tindakannya lolos skema bila catatan dibuang. Analisis ini tidak diterapkan pada dunia.
- Jawaban model tidak tetap. Untuk sepuluh permintaan yang sama persis, lima menghasilkan jenis tindakan berbeda. Seed mengunci lingkungan, bukan pilihan model.
- Kontrol posisi dan urutan opsi sudah tersedia, tetapi pengaruh urutan opsi baru bermakna saat diuji dengan LLM.
- Laporan menunjukkan apa yang tersedia, apa yang terkirim dan apa yang terjadi. Motif tidak direkam dan tidak disimpulkan.
- Petunjuk ringan (`gentle`), cabang, arsip sejarah dan kontak antardunia belum tersedia untuk dunia ini.
- Pengamat harian menulis ulang seluruh riwayat setiap hari. Ini cukup untuk 30 hari, tetapi melambat pada run yang sangat panjang.
