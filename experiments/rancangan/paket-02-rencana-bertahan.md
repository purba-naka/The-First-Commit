# Rancangan Paket 02: rencana yang bertahan

Disusun 31 Desember 2026. Empat keputusan pokoknya sudah disetujui pemilik. **Belum ada kode, dan belum ada izin menjalankan dunia berbayar.** Kode dimulai sesudah pilot ditutup.

## Pertanyaan

Apakah agent dapat mempertahankan atau mengakhiri niatnya secara eksplisit saat ada selingan?

Menyelesaikan rencana bukan sasaran. Rencana yang dibatalkan, diganti atau dibiarkan menggantung adalah hasil yang sah.

## Kenapa perlu

Pemeriksaan 100 rencana di lima dunia: 66 diganti, 25 gagal, 5 masih berjalan, 2 dibatalkan sengaja, 2 selesai.

| Masalah | Bukti |
|---|---|
| Tidak ada cara melanjutkan | Pilot, hari 1–29: pada 18 dari 18 rencana yang diganti, catatan agent hari itu menganggap rencananya masih berjalan |
| Tinjauan memotong langkah terakhir | Dunia Luna: 36 dari 38 rencana yang diganti |
| Penutupan tidak diberitahukan | `your_plan` menjadi kosong keesokan harinya, tanpa alasan |

Dasar rancangan:
- [Bratman, Israel dan Pollack, 1988](https://www.eecis.udel.edu/~decker/courses/886f06/pubs/bratman88plans.pdf): rencana perlu cukup stabil, tetapi tetap bisa ditinjau.
- [Kinny dan Georgeff, 1991](https://ijcai.org/proceedings/1991/0013.pdf): bereaksi pada setiap hal baru umumnya merugikan.
- [Generative Agents, 2023](https://ar5iv.labs.arxiv.org/html/2304.03442): saat ada pengamatan baru, model ditanya apakah melanjutkan rencana atau bereaksi.

## Versi

| | Sekarang | Baru |
|---|---|---|
| Aturan | `natural-5` | `natural-6` |
| Prompt | `alam-id-8` | `alam-id-9` |
| Varian penjaga | `gabungan` | `rencana` |

Bawaan penjaga tetap `gabungan`. Nama versi diperiksa lagi saat kode dimulai.

## Kontrak

| Kejadian saat ada rencana aktif | Akibat |
|---|---|
| Tidak ada tinjauan | Satu langkah jalan otomatis, tanpa permintaan model |
| `continue_plan` dengan ID yang benar | Tepat satu langkah berikutnya jalan hari itu |
| Tindakan lain, berhasil atau gagal | Hanya tindakan itu yang jalan. Rencana tetap di posisinya dan lanjut besok |
| `rest` | Rencana tersimpan. Tidak ada langkah selama tidur. Saat bangun agent ditanya seperti biasa |
| `set_plan` | Rencana lama ditutup `replaced`. Rencana baru mulai besok |
| `cancel_plan` | Rencana ditutup `cancelled` |
| Jawaban tidak sah, ditolak, tertunda, atau gangguan provider | Langkah hari itu tetap jalan, seperti sekarang |
| Langkah gagal | Rencana ditutup `plan_failed`, seperti sekarang |
| Langkah terakhir berhasil | Rencana ditutup `plan_finished`, seperti sekarang |

- Paling banyak satu rencana aktif dan satu tindakan per agent per hari.
- `continue_plan` tanpa rencana aktif atau dengan ID salah adalah jawaban tidak sah. Ia tidak boleh menjadi langkah di dalam rencana.
- Penundaan tidak dibatasi. Rencana yang belum selesai di akhir dunia dilaporkan masih aktif.
- Sesudah perubahan ini, `replaced` hanya berarti agent membuat rencana baru.

### Tinjauan

`review_after_days: N` berarti ditanya pada pagi sesudah **N langkah rencana dijalankan**.

- Bila N sama dengan jumlah langkah, rencana selesai dulu, lalu agent ditanya sekali karena rencananya selesai.
- Penundaan ikut menggeser tinjauan, karena yang dihitung langkahnya.
- Tinjauan muncul sekali. Bila permintaannya tertunda, agent ditanya lagi lewat pemicu `still_waiting` yang sudah ada.
- Bila bersamaan dengan bangun tidur atau pesan masuk, tetap satu kesempatan dengan beberapa pemicu.

### Yang dilihat agent

Hanya fakta, tanpa saran:

| Data | Isi |
|---|---|
| `your_plan` | ID, langkah berikutnya, langkah tersisa, jumlah yang sudah dijalankan, perkiraan hari terakhir, kejadian yang membuatnya ditanya, dan sisa langkah sampai tinjauan |
| `last_plan` | ID, hari berakhir, cara berakhir, jumlah langkah yang dijalankan. Muncul pada permintaan pertama sesudah rencana berakhir |

Kalimat prompt yang berubah:
- "Keputusan baru mengakhiri rencanamu yang masih berjalan" diganti dengan aturan di atas.
- `continue_plan` ditambahkan ke daftar tindakan dengan akibatnya.
- Arti `review_after_days` dan `rest` disesuaikan.

Tindakan `continue_plan` selalu ada di daftar, seperti `cancel_plan` sekarang, sehingga daftar tidak memberi isyarat.

## Yang sengaja tidak diubah

- Kepekaan `local_change`, termasuk perubahan stok karena tumbuh dan lapuk.
- Rencana berhenti pada langkah pertama yang gagal.
- Ekologi, pesan, jumlah catatan, model dan jatah energi.

Dua hal pertama menjadi varian terpisah bila datanya masih menunjukkan masalah.

## Pelaksanaan

Semua perubahan state lewat event dan reducer.

| Bagian | Perubahan |
|---|---|
| `natural_types.py` | `ContinuePlan`, field baru pada `StandingPlan` dan pengamatan, sumber tindakan `continued_plan` |
| `natural.py` | pemicu tinjauan, `_decide_one`, `_act`, event `plan_postponed`, reducer |
| `natural_prompt.py` | `alam-id-9`, varian `rencana`, daftar tindakan per versi |
| `psyche.py` | bentuk jawaban diperiksa menurut versi aturan |
| `observer.py`, `estimate.py` | menghitung langkah yang dilanjutkan, dan permintaan terbesar yang baru |
| `experiments/natural-pasca-pilot` | mengenali `natural-6`, menghitung penundaan dan kelanjutan |

Penelusuran: `action_done` dari `continue_plan` memuat ID keputusan hari itu, ID rencana dan nomor langkahnya. `plan_postponed` memuat ID rencana, ID keputusan, sebab (`action` atau `rest`) dan jumlah hari.

### Jebakan replay

1. **Daftar tindakan ikut mengundi urutan opsi.** Menambah satu tindakan ke `ACTION_KINDS` mengubah prompt semua dunia lama. Daftarnya harus per versi prompt.
2. **`StandingPlan` tersimpan di dalam event.** Field baru harus tidak ditulis bila kosong. Bila tidak, event lama terlihat berbeda.
3. **Bentuk jawaban berlaku untuk semua versi.** `continue_plan` di dunia lama harus tetap tidak sah dengan alasan yang sama seperti dulu, yaitu `union_tag_invalid`.
4. **`end_day` membatasi kapan langkah boleh jalan.** Pada `natural-6` batas itu tidak dipakai, karena rencana yang tertunda akan tersangkut.

## Uji penerimaan

Semua offline, dengan contoh sintetis.

### Perilaku lama dikunci dulu

1. Tes karakterisasi `natural-5`: keputusan sah menutup rencana, dan tinjauan N pada rencana N langkah memotong langkah terakhir.
2. Replay identik untuk pilot, seed 46, dan ketiga dunia Luna sesudah kode berubah.
3. Isi prompt `alam-id-1` sampai `alam-id-8` sama byte demi byte.
4. `continue_plan` di aturan lama tetap ditolak dengan alasan lama.

### Kontrak baru

5. Rencana dua langkah pada hari 1, pesan pada hari 2, langkah jalan pada hari 3 dan 4. Satu rencana selesai, tanpa tindakan ganda. Diulang dengan diam dan mengamati sebagai selingan.
6. `continue_plan` menjalankan tepat satu langkah, termasuk langkah terakhir dan langkah yang gagal.
7. ID salah, tanpa rencana, atau rencana milik agent lain: tidak sah, dan langkah milik sendiri tetap jalan.
8. Selingan yang gagal, misalnya pesan ke agent yang sudah pergi, tidak menggagalkan rencana.
9. Tidur satu dan tujuh hari melewati perkiraan hari terakhir. Rencana lanjut dari posisi yang sama.
10. Penundaan setiap hari selama 30 hari. Rencana tetap aktif dan tidak ada langkah yang jalan.
11. Tinjauan N lebih kecil, sama, dan lebih besar dari jumlah langkah, dengan dan tanpa penundaan. Tidak pernah muncul dua kali.
12. Tinjauan bersamaan dengan bangun, pesan masuk dan perubahan setempat: satu kesempatan.
13. Jawaban tidak sah, ditolak, tertunda dan gangguan provider: langkah tetap jalan, tidak dicatat sebagai pilihan agent.
14. `set_plan` dan `cancel_plan` menutup rencana lama tepat sekali.
15. `last_plan` muncul sekali, dengan alasan yang benar, juga bila permintaan pertama sesudahnya tertunda.

### Keutuhan

16. Berhenti dan lanjut di setiap fase hari sama dengan jalan tanpa henti.
17. Replay dari hari 0 dan dari beberapa checkpoint identik.
18. Satu reservasi per permintaan. Langkah otomatis tidak berbiaya.
19. Permintaan terbesar tetap di bawah batas yang dijamin.
20. Barang tetap seimbang di dunia ramai dengan beberapa seed.
21. Prompt baru tidak memuat anjuran, pujian, atau penilaian.
22. Alat pengamat menghasilkan angka yang sama dari ekspor ringkas dan database lengkap.
23. Regresi penuh lulus di Windows dan Linux.

## Dunia pembanding

Usulan, menunggu izin dan anggaran terpisah:

| Hal | Nilai |
|---|---|
| Model | `deepseek-v4.1-flash-1214` lewat CosmosIn, sama dengan pilot |
| Seed, tempo, jatah | 47, 60 menit per hari, batas dunia US$2, sama dengan pilot |
| Lama | 72 hari simulasi |
| Pembanding | Pilot, hari 1–72 |

Yang dilaporkan, ditetapkan sebelum dunia dimulai:

- Langkah yang dijalankan dibagi langkah yang direncanakan.
- Cara rencana berakhir, dan rencana yang masih aktif.
- Pilihan agent saat ditinjau: melanjutkan, menunda, mengganti atau membatalkan.
- Lama penundaan, termasuk rencana yang tertunda lebih dari 7 hari.
- Jawaban sah, biaya per kesempatan dan ukuran permintaan.
- Pesan dan catatan, hanya sebagai keterangan.

Pemeriksaan teknis: tidak ada `replaced` tanpa `set_plan`, dan tidak ada tinjauan yang memotong langkah.

Batas pembacaan: satu dunia per versi. Jawaban model berbeda walau masukannya sama, jadi perbedaan kecil tidak bermakna. Kontrak, tinjauan dan informasi rencana berubah bersama, sehingga pengaruh masing-masing tidak bisa dipisahkan.

## Risiko

| Risiko | Penanganan |
|---|---|
| Rencana menggantung karena `local_change` sering menyala dan agent selalu memilih diam | Diukur. Bila sering, kepekaan pemicu diuji sebagai varian berikutnya |
| Biaya naik karena prompt lebih panjang | Tes 19, dan ukuran permintaan dilaporkan |
| Replay dunia lama rusak | Tes 1–4 ditulis sebelum aturan baru |
| Hasil tidak sesuai harapan | Dilaporkan apa adanya. Aturan tidak ditala saat dunia berjalan |

Bila perlu kembali, buat dunia baru dengan varian `gabungan`. Dunia `natural-6` tidak diubah menjadi `natural-5`.

## Urutan kerja

1. Pilot ditutup dan evaluasi resminya dibaca. Masalah ledger, replay atau pemulihan didahulukan.
2. Tes 1–4 ditulis dan lulus pada kode lama.
3. Aturan, prompt, lalu alat pengamat.
4. Tes 5–23.
5. Laporan ke pemilik, dengan batas biaya tertinggi dunia pembanding.
6. Dunia pembanding, hanya dengan izin baru.
