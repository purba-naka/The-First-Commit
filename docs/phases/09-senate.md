# 09 · SENATE · Organisasi dan pemerintahan

**The First Commit · v0.5**  
[Master plan](../MASTER_PLAN.md) · [Aturan MVP](../PLAN.md) · [← Fase 08](08-genesis.md) · [Fase 10 →](10-chronicle.md)

## Target demo

**Masyarakat dapat mengubah distribusi energi secara terbatas.** Berikan kemampuan berorganisasi, berkontribusi, memilih dan keluar. Amati apakah kelompok benar-benar memilih untuk membentuk institusi. Jangan menentukan ideologi sejak awal.

**Bekal dari fase 08** — Strategi diwariskan tanpa menyalin hak premium.

## Aturan implementasi

Konstitusi berisi aturan yang disetujui dan versi yang berlaku. Kontrak kelompok menyimpan anggota, kas, prosedur suara dan aturan keluar. Hukum fisika, anggaran nyata, izin jaringan dan tarif provider berada di luar ruang voting.

## Urutan pekerjaan

- [x] **09.1** Tambahkan kelompok sukarela dan kas bersama berbasis transfer. Mulai dari satu jenis proposal, distribusi kuota Æ yang sudah dilepas untuk kelompok.
- [x] **09.2** Bekukan daftar pemilih saat proposal dibuka. Contoh konstitusi uji memakai kuorum 60%, mayoritas sederhana suara sah, hasil seri gagal. Versikan prosedur sebelum pemungutan.
- [x] **09.3** Hitung dampak pada alokasi yang belum terikat. Validasi saat pengajuan dan aktivasi. Jika hak berubah, kembalikan proposal untuk revisi. Terapkan perubahan pada batas hari berikutnya.
- [x] **09.4** Bandingkan distribusi merata, beasiswa berbasis bukti penghematan dan kebijakan pilihan agent. Ukur ketimpangan kesempatan berpikir, rumah tangga terburuk, inovasi bersih dan konsentrasi suara.

## Uji penerimaan

- [x] **T09.1** Usul 500 Æ × 250 warga membutuhkan 125.000 Æ. Tolak jika jatah tersedia hanya 100.000 Æ meski seluruh anggota menyetujuinya.
- [x] **T09.2** Suara ganda, keanggotaan baru setelah pembukaan atau proposal mengubah batas API → tidak sah.
- [x] **T09.3** Dua proposal lolos memakai saldo sama → validasi ulang sebelum aktivasi kedua. Kas tidak boleh negatif.
- [x] **T09.4** [Safeguard](../SAFEGUARDS.md) · Proposal yang melonggarkan filter gateway atau memberi agent akses key → ditolak sebelum voting dan tanpa API.

## Bukti selesai

Sediakan kronologi proposal sampai perubahan hukum, daftar event pengesahan dan perbandingan sebelum/sesudah. Catat juga jika agent tidak pernah membentuk kelompok.

## Catatan pelaksanaan

- **Status** — Lulus uji offline. Belum pernah diuji dengan LLM, dan mode live dengan pemerintahan masih ditolak.
- **Eksperimen** — [Perbandingan empat cara](../../experiments/senat-20261224T195952-fixture/decision.md) pada dua skenario dan lima seed, dengan jatah awal timpang dari total 15.000 Æ. [Kronologi hukum](../../experiments/senat-20261224T195952-fixture/laws.md) memuat satu dunia dari usulan sampai hukum berlaku.
- **Pemerataan** — Pada skenario ketat, Gini kesempatan berpikir turun dari 0,325 tanpa kelompok menjadi 0,193 dengan bagi rata, 0,145 dengan beasiswa dan 0,265 dengan pilihan warga. Skor kebutuhan hampir tidak berubah: 296 di semua cara pada ketat, 283 sampai 285 pada geser.
- **Biaya politik** — Rapat dan voting memakan sekitar 3.500 Æ, hampir seperempat dari total. Keputusan berbayar turun dari 31 menjadi 23 sampai 24.
- **Demokrasi melemah** — Usulan lolos dan kalah per putaran bergeser dari 22/2 ke 15/10 lalu 7/14. Dari 26 kekalahan, 15 karena kuorum. Suara yang gagal karena energi habis naik dari 0 ke 16 lalu 46. Warga yang kehabisan energi juga kehilangan suaranya.
- **Konsentrasi** — Median 83,5% hukum berasal dari satu pengusul teratas, tetapi hanya 17 hukum berlaku di 10 dunia. Giliran bicara diundi, karena urutan ID sempat memberi warga pertama monopoli usulan.
- **Dua hukum, satu kas** — Hukum dengan dukungan terbanyak berlaku lebih dulu. Sisanya divalidasi ulang dan dikembalikan bila kas atau hak anggota berubah. Ini terjadi 27 kali.
- **Energi** — Iuran dan pembagian memindahkan Æ antar warga tanpa menciptakan yang baru. Ledger mengikuti setiap event.
- **Batas saat ini** — Sikap politik berasal dari rumus buatan tangan. Kelompok terbentuk di 10 dari 10 dunia, tetapi itu belum menunjukkan bahwa agent LLM akan memilih berorganisasi. Baru ada satu kelompok per dunia dan satu jenis usulan. Inovasi bersih tidak terukur karena dunia ini tidak memuat penemuan skill.

**Berikutnya** — [10 · CHRONICLE · Sejarah dan percabangan](10-chronicle.md)
