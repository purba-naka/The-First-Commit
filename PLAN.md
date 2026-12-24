# The First Commit
## Rencana implementasi v0.1 · Peradaban dengan energi terbatas

**Pertanyaan pertama** — Bisakah 10 agent memenuhi kebutuhan kota selama 30 hari simulasi dengan lebih sedikit panggilan API, tanpa menurunkan kualitas layanan?

Mulai dari satu kota, satu pasar, dan satu krisis pasokan. Agent boleh merencanakan produksi, bernegosiasi, dan mengubah strategi. Mesin simulasi menghitung hasilnya. Setiap panggilan LLM memakai API pihak ketiga. Tidak ada model lokal.

**Langkah pertama hari ini** — Kerjakan PR 01 dan PR 02 di bagian 4. Targetnya satu simulasi yang bisa diputar ulang dari terminal, tanpa akun provider atau biaya API.

## 1. Keputusan sebelum menulis kode

| Keputusan | Default usulan | Alasan |
|---|---|---|
| Sumber kecerdasan | Hanya API pihak ketiga | Semua biaya generatif lewat satu pintu, termasuk ringkasan dan evaluasi |
| Mode awal | `fixture`, jaringan mati | Respons contoh yang diketik manual cukup untuk menguji aturan dunia |
| Waktu | 10 menit nyata per hari simulasi, bisa diubah | 144 hari simulasi per hari nyata jika tidak ada jeda |
| Populasi | 10 agent, seed 42, tanpa kelahiran dulu | Mengisolasi efek waktu dan energi |
| Anggaran | Contoh $10 per 30 hari nyata, akses berbayar mati secara default | Nilai ini belum disetujui sebagai pengeluaran |
| Penyimpanan | Python 3.12+, Pydantic, SQLite, pytest, satu proses | Mudah dibangun dan diperiksa sendiri. Pindah ke PostgreSQL sebelum menambah banyak penulis |
| Evaluasi | Skor dari inventaris, kontrak, biaya, dan waktu | Agent tidak menilai keberhasilannya sendiri |
| Antarmuka | CLI dan laporan JSON lebih dulu | Dashboard membaca kejadian yang sama setelah simulasi stabil |

**Tiga hal yang perlu dipastikan sebelum mode berbayar** — Pilih provider dan ID model persisnya, verifikasi tarif beserta aturan penagihan, lalu tetapkan batas pengeluaran nyata. DeepSeek, Astra, dan Opus masih kandidat. Jangan mengasumsikan tier atau tarif dari nama model.

## 2. Dunia pertama — Krisis di Pasar Fajar

Kota butuh pangan dan air. Sepuluh rumah tangga punya kemampuan produksi berbeda. Mereka harus menemukan cara bekerja sama saat kapasitas produksi berubah.

### Aturan skenario yang bisa langsung diuji

- Setiap rumah tangga mulai dengan 2 pangan, 2 air, dan 100 Credits (₡). Setiap hari, masing-masing membutuhkan 1 pangan dan 1 air. Kebutuhan yang tidak terpenuhi dicatat. Tidak ada kematian di v0.1.
- Lima produsen pangan masing-masing menghasilkan 3 pangan per hari. Lima produsen air masing-masing menghasilkan 3 air. Selama hari 11–15, hasil setiap produsen air turun menjadi 1. Pasokan pulih pada hari 16.
- Agent memilih jumlah yang ditawarkan, harga satuan dalam ₡ bulat positif, jumlah yang dibutuhkan, dan lama rencana, maksimal 7 hari. Agent boleh menyimpan persediaan atau menahan transaksi.
- Setiap hari, proses perubahan pasokan → produksi → observasi → keputusan → perdagangan → konsumsi → laporan. Bekukan observasi sebelum keputusan supaya urutan respons API tidak memberi keuntungan.
- Cocokkan penawaran jual termurah dengan tawaran beli tertinggi untuk barang yang sama. Gunakan harga penjual jika harga cocok. Pecahkan seri dengan urutan acak dari seed harian yang tercatat. Larang transaksi dengan diri sendiri, stok negatif, dan belanja melebihi saldo.
- Setiap akhir hari, kurangi tiap barang yang tersedia sebanyak satu per rumah tangga. Satu **hari kebutuhan terpenuhi** berarti rumah tangga mengonsumsi keduanya. Skor maksimum 10 × 30 = 300.
- Agent hanya melihat stok dan saldo sendiri, harga publik terakhir, reputasi mitra, serta pengumuman hari ini. Simpan jadwal krisis di engine. Jangan bocorkan perubahan di masa depan ke prompt.
- Ketika tidak ada keputusan baru, jalankan rencana yang masih valid. Jika rencana kedaluwarsa, gunakan kebijakan cadangan yang sama untuk semua kelompok dan tandai di laporan.

**Skenario kedua** — Angka di atas tidak menimbulkan kekurangan air, jadi `pasar_fajar_ketat` menambahkan batas simpan 5 unit per barang dan krisis hari 11–20. Alasannya ada di [catatan fase 01](phases/01-pasar.md).

**Kebijakan pembanding** — Simpan satu unit barang produksi sendiri, jual maksimal dua unit sisanya seharga 1 ₡, dan beli satu unit barang lain seharga maksimal 1 ₡. Uji apakah menimbun cadangan atau mengubah strategi saat krisis memperbaiki hasil.

### Contoh keputusan yang sah

```json
{
  "action": "set_plan",
  "sell": {"item": "food", "qty_per_day": 2, "price": 1},
  "buy": {"item": "water", "qty_per_day": 1, "price": 1},
  "valid_days": 5,
  "review_on": ["supply_change", "trade_failed"]
}
```

Engine memvalidasi skema, hak, kapasitas dan saldo pada setiap eksekusi. Respons invalid memicu kebijakan cadangan. Batasi satu permintaan keputusan per agent per hari simulasi dan gabungkan pemicu yang datang bersamaan. Jangan mengeksekusi kode, perintah shell, atau URL dari respons agent.

## 3. Hukum waktu dan energi

### CHRONOS — Tiga jam yang terpisah

| Jam | Yang dihitung | Yang boleh mengubahnya |
|---|---|---|
| Waktu nyata | Anggaran, batas provider, timeout | Jam UTC tepercaya dan waktu monoton untuk durasi |
| Waktu dunia | Kalender, produksi, kontrak, usia | Antrean kejadian menurut hari, fase, dan nomor urut |
| Waktu kognitif | Kesempatan mengambil keputusan | Pemicu relevan, distribusi energi, dan hasil keputusan |

Sediakan `pause`, `resume`, `step-day`, `run-until` dan `next-event`. Saat mempercepat, tetap proses semua konsekuensi ekonomi. Lewati hanya interval tanpa perubahan. Hentikan kemajuan fase keputusan sampai hasil terkumpul atau batas tunggu nyata tercapai. Abaikan aksi terlambat untuk state yang sudah berubah, tetapi tetap rekonsiliasi biayanya.

Pada mode live, percepatan **tidak** mencetak energi atau menghapus rate limit. Jika permintaan melebihi kapasitas, dahulukan agent yang paling lama menunggu dalam kelompok prioritas yang sama. Catat penundaan. Pilihan otomatis berikutnya adalah memperlambat dunia atau melanjutkan rencana lama. Jangan membuat antrean retry tanpa batas.

### AETHER — Dua buku besar yang tidak boleh tercampur

1. **Ledger biaya nyata** menyimpan batas global dalam USD, reservasi, biaya aktual, dan transaksi yang belum pasti. Semua provider, percobaan, dan timeline berbagi batas ini. Simpan terpisah dari snapshot dunia.
2. **Ledger Aether** membagi hak pemakaian anggaran kepada dunia dan agent. Satu Æ setara satu mikro-USD. Credits merupakan uang pasar dan tidak menciptakan hak API. Saldo awal agent diambil dari pool yang sudah dialokasikan. Saldo lama tidak boleh ditambahkan lagi ke batas siklus baru.

Gunakan bilangan bulat untuk Æ dan aritmetika desimal presisi untuk tarif. Bulatkan reservasi ke atas. Versikan setiap daftar harga. Jangan menebak biaya ketika harga, model tujuan, atau batas keluaran berbayar tidak diketahui.

| Contoh alokasi 30 hari nyata | Total | Penggunaan |
|---|---:|---|
| Kehidupan 60% | 6.000.000 Æ | Keputusan agent, termasuk percakapan |
| Riset 25% | 2.500.000 Æ | Uji model, invensi dan evaluasi berbayar |
| Cadangan 15% | 1.500.000 Æ | Ketidakpastian biaya, terkunci untuk agent |

Untuk ilustrasi, lepaskan 200.000 Æ kehidupan per hari nyata. Pada kecepatan 144 hari simulasi per hari nyata, rata-ratanya 1.389 Æ per hari simulasi. Jika satu keputusan menghabiskan 385 Æ, 10 agent mendapat rata-rata satu keputusan per agent setiap **2,77 hari simulasi**. Angka 385 Æ adalah contoh hitung, bukan tarif provider. Ukur biaya aktual sebelum menambah populasi.

**Uji cepat** — Jatah proporsional 30 hari simulasi sekitar 41.666 Æ untuk seluruh kota, cukup untuk 108 panggilan contoh. Di mode fixture gunakan saldo sintetis. Di mode live, gunakan hanya alokasi yang tersedia dari ledger nyata.

### Alur wajib setiap permintaan berbayar

1. Hitung batas biaya input, output, reasoning yang ditagihkan, dan biaya tambahan dengan tarif tanpa diskon cache. Nonaktifkan fallback otomatis provider yang tidak bisa dibatasi.
2. Dalam satu transaksi, cek sisa global, pool, agent, dan run. Reservasi biaya maksimum pada semuanya dengan ID permintaan unik. Tolak jika tidak cukup.
3. Kirim melalui satu gateway. Catat provider, versi model, ID provider, token yang ditagihkan, latensi, dan hasil validasi. Simpan kunci hanya di environment gateway.
4. Selesaikan biaya aktual dan kembalikan selisih sekali saja. Jika timeout setelah pengiriman, tandai `unknown` dan tahan reservasi sampai rekonsiliasi. Jangan otomatis mengirim ulang.
5. Hentikan paid inference jika biaya aktual melampaui reservasi, metering tidak dapat dipercaya, atau limit tercapai. Tetap jalankan simulasi deterministik.

**Batas aplikasi tidak menjamin nominal faktur.** Gunakan proyek/key terpisah, saldo prabayar tanpa isi ulang otomatis atau hard cap provider yang benar-benar menghentikan layanan bila tersedia. Periksa pajak, markup, dan keterlambatan penagihan. Jika provider hanya menawarkan peringatan, pertimbangkan risiko tersebut sebelum menjalankan simulasi tanpa pengawasan.

### Safeguard provider

Gunakan [kontrak safeguard](SAFEGUARDS.md) sebelum memproses output sebagai aksi. Penolakan dan filter menghentikan permintaan terkait tanpa retry, delegasi atau ganti model. Jalankan hanya rutinitas independen yang tervalidasi atau lewati aksi. Rekonsiliasi biaya meski respons diblokir. Keputusan berikutnya yang tidak terkait tetap berjalan.

## 4. Urutan implementasi

Setiap PR di bawah adalah satu unit kerja yang dapat diuji. Nama perintah merupakan rancangan CLI untuk dibuat.

### PR 01 · Kerangka dan mesin waktu

- [x] Buat `pyproject.toml`, `src/first_commit/`, `tests/`, `scenarios/pasar_fajar.json`, dan `.env.example` tanpa kredensial. Abaikan file rahasia, database dan log mentah di Git.
- [x] Definisikan `WorldState`, `AgentState`, `Event`, `Plan`, dan `RunConfig`. Pisahkan fungsi perubahan state dari akses jaringan dan waktu nyata.
- [x] Buat antrean kejadian yang stabil, seed tetap, penyimpanan event, serta checkpoint akhir hari berisi state, antrean dan keadaan generator acak.
- [x] Uji bahwa 30 hari langsung dan 12 hari + restart + 18 hari menghasilkan state akhir identik, tanpa memproses suatu event dua kali.

**Selesai ketika** kalender dapat maju 30 hari dalam hitungan detik pada mode fixture tanpa jaringan.

### PR 02 · Pasar dan laporan pertama

- [x] Implementasikan aturan bagian 2, kebijakan pembanding, dan respons contoh. Catat penyebab tiap keputusan, transaksi, kegagalan dan pemakaian rencana lama.
- [x] Tambahkan tes pasokan hari 10, 11, 15, dan 16. Verifikasi total Credits selalu 1.000, stok tidak negatif, dan transaksi memindahkan barang serta pembayaran secara atomik.
- [x] Buat laporan per hari dan per agent. Tampilkan skor kebutuhan, agent terburuk, jumlah keputusan, keputusan yang ditunda, pemakaian fallback, dan biaya.

**Selesai ketika** hasil krisis dapat dijelaskan dari transaksi individual, termasuk siapa yang kekurangan air dan mengapa.

### PR 03 · Ledger dan pengaman biaya

- [x] Buat gateway palsu dengan tarif contoh dan jam UTC yang dapat dikendalikan dalam tes. Pisahkan biaya simulasi dari uang nyata.
- [x] Terapkan reservasi, penyelesaian, rekonsiliasi, batas run, tombol penghentian, dan penolakan saat harga tidak diketahui.
- [x] Uji dua permintaan bersamaan yang masing-masing membutuhkan 700 Æ saat sisa 1.000 Æ. Hanya satu boleh lolos.
- [x] Uji restart saat timeout, respons ganda, pergantian siklus, percepatan 100× dan pemulihan snapshot. Tidak satu pun boleh menghapus tagihan atau menciptakan jatah tambahan.

**Selesai ketika** saldo dan reservasi dapat direkonsiliasi dari log setelah setiap skenario gagal.

### PR 04 · Satu provider, satu model murah

- [ ] Jalankan fixture penolakan, filter parsial, rate limit dan status ambigu dari [SAFEGUARDS.md](SAFEGUARDS.md). Pastikan tidak ada eskalasi atau pencatatan teks sensitif.

- [ ] Tambahkan adapter `decide(observation, limits) -> outcome + decision? + usage?`. Gunakan schema JSON yang sama untuk fixture dan API. Batasi konteks pada data publik dan memori ringkas yang relevan.
- [ ] Periksa tarif terkini, batas output termasuk reasoning, kebijakan penyimpanan data, dan dukungan ID request. Pakai data sintetis. Matikan retry otomatis SDK.
- [ ] Pisahkan mode `live` dari fixture. Wajibkan pengaktifan eksplisit, key khusus dan batas run. Usulan uji pertama maksimum $0,05 atau 5 panggilan, mana yang tercapai lebih dahulu. Batas ini bagian dari budget global.
- [ ] Cocokkan ledger dengan usage provider sebelum memperbesar run. Simpan keputusan yang sudah divalidasi agar bisa diputar ulang tanpa panggilan baru.

**Selesai ketika** satu keputusan live mengubah transaksi, biayanya cocok dengan usage provider, dan replay tidak menimbulkan tagihan.

### PR 05 · Eksperimen pertama dan keputusan lanjut

- [ ] Pisahkan proporsi penolakan model, blokir lokal, kegagalan teknis dan kualitas aksi cadangan. Tetap hitung semua biaya. Jangan mengubah skor kompetensi atau reputasi karena penolakan.

- [ ] Bandingkan tiga strategi pada seed, krisis, populasi, dan batas energi yang sama. Jalankan tes awal di fixture, lalu ukur perilaku model dengan API jika sudah diaktifkan.
- [ ] A menjalankan aturan tetap. B meminta keputusan setiap hari selama saldo tersedia. C memakai rencana tujuh hari dan bangun ketika ada perubahan pasokan atau transaksi gagal.
- [ ] Jalankan setidaknya lima seed berpasangan sebagai uji eksplorasi. Laporkan median, rentang dan selisih per seed. Jangan menyimpulkan keunggulan model dari hasil fixture.
- [ ] Bandingkan biaya aktual, hari kebutuhan terpenuhi dari 300, skor rumah tangga terburuk, waktu pulih, dan proporsi keputusan yang digantikan fallback.

**Target awal** — C menghemat minimal 25% biaya aktual dibanding B dengan penurunan skor maksimal 2 poin persentase dan tanpa memperburuk skor rumah tangga terburuk. Jika B dan C sama-sama mentok budget, bandingkan hari terpenuhi per anggaran tetap. Jika A unggul, pertahankan aturan untuk tugas ini dan cari kasus baru yang memang butuh penalaran.

## 5. Rancangan CLI dan artefak

```bash
# Target PR 01–02. Tidak memerlukan API key.
first-commit run --scenario pasar_fajar --mode fixture --seed 42 --days 30
first-commit report --run latest
first-commit replay --run latest --offline
pytest -q
```

| Lokasi target | Isi |
|---|---|
| `src/first_commit/chronos.py` | Jam dunia, antrean, pause dan resume |
| `src/first_commit/market.py` | Produksi, transaksi, konsumsi dan skor |
| `src/first_commit/agents.py` | Observasi, memori, rencana dan validasi aksi |
| `src/first_commit/aether.py` | Reservasi, biaya dan rekonsiliasi lintas dunia |
| `src/first_commit/cortex.py` | Keputusan memakai aturan, rencana atau model |
| `src/first_commit/providers/` | Fixture, replay dan adapter API pihak ketiga |
| `runs/<id>/` | Konfigurasi tersanitasi, peristiwa, checkpoint dan laporan |
| `private/billing.sqlite` | Ledger global di luar direktori run dan snapshot |

## 6. Setelah v0.1 — Hubungkan sistem satu per satu

| Tahap | Tambahan | Bukti sebelum lanjut |
|---|---|---|
| v0.2 · CORTEX | Model kedua, trial upgrade per kategori, downgrade, kuota premium | Hasil berpasangan pada tugas sebanding menunjukkan manfaat terukur setelah biaya trial |
| v0.3 · TRUST dan AKASHA | Reputasi per mitra dari kontrak, rencana bersama, lisensi dibayar dalam Credits | Penghematan bersih setelah biaya penemuan dan validasi, tanpa pembayaran ganda |
| v0.4 · GENESIS | DNA hemat energi, horizon perencanaan, mutasi, hibernasi dan keturunan | Kelahiran tidak mencetak Æ. Keturunan tidak mewarisi hak premium |
| v0.5 · SENATE | Organisasi, proposal dan voting atas distribusi energi | Hasil voting hanya mengubah kebijakan dalam alokasi yang tersedia |
| v0.6 · CHRONICLE | Snapshot Git, fork, replay dan kontak antarperadaban | Fork baru mulai tanpa jatah live sampai ada transfer alokasi dari ledger global |
| v0.7 · ORACLE | Dashboard waktu, energi, silsilah dan riwayat krisis | Semua grafik cocok dengan event log. Ringkasan LLM opsional ikut ditagih |
| v1.0 · GOD MODE | Kelangkaan energi, Great Silence, The Death of the Sun | Saat paid inference dimatikan, laporkan fungsi yang bertahan dan kapan layanan memburuk |

### Kebijakan upgrade dan downgrade untuk v0.2

- Pisahkan model default, model tertinggi yang diizinkan, dan model yang dipakai sekarang. Simpan bukti per jenis tugas dan versi model.
- Uji dua model pada observasi identik tanpa menerapkan kedua aksi ke dunia utama. Gunakan salinan state untuk menilai dampaknya. Tagih keduanya ke anggaran riset.
- Mulai dengan 20 pasangan tugas sebagai pilot. Periksa apakah kegagalan berasal dari data, prompt, tool atau model. Jika bukti belum jelas, pertahankan tier lama.
- Berikan akses terbatas bila kualitas membaik secara konsisten dan manfaatnya sebanding dengan biaya tambahan. Coba downgrade jika alternatif lebih murah setara dalam dua periode evaluasi. Terapkan jeda evaluasi agar tier stabil.
- Simpan keputusan, alasan singkat, ID model, hasil eksternal dan biaya. Reputasi sosial atau kegagalan yang disengaja tidak cukup untuk memperoleh akses premium.

## 7. Definisi selesai untuk prototipe pertama

Demo dimulai dari terminal. Sepuluh rumah tangga berdagang, krisis air terjadi, dan setidaknya satu keputusan mengubah hasil pasar. Kita bisa menelusuri keputusan itu dari observasi sampai biaya, memutar ulang sejarah tanpa tagihan, mempercepat kalender tanpa mencetak energi, serta menghentikan semua panggilan API tanpa merusak state dunia.

**Pertanyaan saat demo** — Berapa banyak hari kebutuhan warga terpenuhi dari setiap dolar, siapa yang tertinggal, dan apakah agent belajar membuat rencana yang lebih baik daripada aturan sederhana?
