# The First Commit · Master plan

**Bisakah sebuah peradaban memperbaiki kehidupan warganya ketika biaya berpikir dibatasi?**

Mulai dengan sepuluh rumah tangga di Pasar Fajar. Ikuti satu keputusan pembelian air dari biaya API, ke hasil perdagangan, sampai dampaknya terhadap warga. Pada v1.0, ulangi krisis yang sama setelah beberapa generasi mewarisi teknologi dan uji apa yang tetap berjalan ketika akses API dihentikan.

**Mulai di [fase 00](phases/00-chronos.md)** untuk menulis kode pertama. [PLAN.md](PLAN.md) menyimpan aturan rinci MVP yang sudah disepakati sebagai titik awal. Dokumen ini memetakan arah sampai v1.0. Tiap tautan fase membuka daftar pekerjaan, uji penerimaan dan bukti selesai. Kotak yang tercentang sudah lulus uji. Fase 00 sampai 05 selesai, fase 06 sampai 11 dan 13 lulus uji offline, fase 12 ditunda. Cara menjalankan, menghentikan dan memulihkan ada di [OPERATIONS.md](OPERATIONS.md).

## 1 · Peta jalan

| Fase dan dokumen kerja | Versi target | Bukti yang ingin dilihat |
|---|---|---|
| [00 · CHRONOS · Kalender dan replay](phases/00-chronos.md) | v0.1 · PR 01 | Dunia bisa berhenti, dilanjutkan, dan diputar ulang |
| [01 · MARKET · Krisis di Pasar Fajar](phases/01-pasar.md) | v0.1 · PR 02 | Sepuluh rumah tangga menghadapi kekurangan air |
| [02 · AETHER · Buku biaya dan hak energi](phases/02-aether.md) | v0.1 · PR 03 | Reservasi membatasi seluruh panggilan dan timeline |
| [03 · CORTEX · Keputusan API pertama](phases/03-api.md) | v0.1 · PR 04 | Satu keputusan provider bisa ditelusuri tanpa tagihan replay |
| [04 · Eksperimen pertama · Harga sebuah rencana](phases/04-eksperimen.md) | v0.1 · PR 05 | Biaya dan kualitas tiga strategi dapat dibandingkan |
| [05 · CORTEX · Promosi dan penurunan model](phases/05-routing.md) | v0.2 | Hak model mengikuti bukti per jenis pekerjaan |
| [06 · TRUST dan MARKET · Kontrak dan jasa kecerdasan](phases/06-trust.md) | v0.3a | Agent bisa menyewa jasa dan menilai mitra |
| [07 · AKASHA · Memori dan teknologi bersama](phases/07-akasha.md) | v0.3b | Satu penemuan dapat digunakan ulang dan diuji nilainya |
| [08 · GENESIS · Keturunan, usia dan hibernasi](phases/08-genesis.md) | v0.4 | Strategi diwariskan tanpa menyalin hak premium |
| [09 · SENATE · Organisasi dan pemerintahan](phases/09-senate.md) | v0.5 | Masyarakat dapat mengubah distribusi energi secara terbatas |
| [10 · CHRONICLE · Sejarah dan percabangan](phases/10-chronicle.md) | v0.6a | Satu keadaan awal menghasilkan dua eksperimen yang dapat diaudit |
| [11 · First Contact · Bahasa dan kontak lintas dunia](phases/11-contact.md) | v0.6b | Dua dunia dapat bertukar pesan tanpa berbagi akses sistem |
| [12 · ORACLE · Dashboard dan observasi](phases/12-oracle.md) | v0.7 | Dari pengeluaran global sampai satu tindakan warga |
| [13 · GOD MODE · Ketahanan dan rilis](phases/13-god-mode.md) | v1.0 | Dunia bertahan saat akses API dihentikan |
| [14 · NATURAL · Individu tanpa misi](phases/14-natural.md) | Natural 1 | Pilihan satu individu dapat ditelusuri tanpa memengaruhi dunianya |

Urutan ini mengikuti PR 01–05 pada MVP. Penanda a dan b memecah satu versi menjadi dua bagian kerja. Modul GENESIS, CORTEX, dan CHRONICLE sudah punya bentuk minimal sejak MVP. Fase bernama sama memperluas kemampuannya.

### Tiga titik keputusan

1. **Sesudah 04** — Jika aturan sederhana menang, pertahankan aturan itu untuk aktivitas rutin. Pindahkan eksperimen LLM ke keputusan yang benar-benar sulit, misalnya kontrak dengan ketidakpastian pasokan.
2. **Sesudah 08** — Periksa apakah penghematan diwariskan dan kebutuhan warga tetap dipenuhi. Jika biaya turun hanya karena warga lebih sering tertidur, revisi ukuran keberhasilan sebelum menambah populasi.
3. **Sesudah 13** — Bedakan kesiapan demo offline, hasil eksperimen live yang sudah diukur, dan kesiapan operasi tanpa pengawasan. Tiap status membutuhkan bukti sendiri.

## 2 · Aturan yang mengikat semua fase

| Hal | Keputusan |
|---|---|
| Model | 100% API LLM pihak ketiga. Tidak ada model lokal. Aturan deterministik, respons fixture dan replay tidak membutuhkan inference |
| Standar awal | Python 3.12+, Pydantic, SQLite satu penulis, pytest, CLI. Tambah FastAPI serta UI setelah data stabil |
| Anggaran | Contoh $10 per 30 hari nyata. Mode awal offline. Nominal ini belum mengaktifkan atau mengizinkan tagihan |
| Kewenangan | Pemilik menetapkan anggaran dan hukum fisika. Warga mengubah aturan masyarakat dalam batas alokasi. Agent mengusulkan tindakan, engine memvalidasi |
| Waktu | Target awal 600 detik nyata per hari simulasi. Laju aktual bergantung pada antrean, latensi, dan sisa energi |
| Bukti | Penilaian oleh fungsi lingkungan dengan data terukur. Cerita, teori simulasi dan kepercayaan warga dicatat sebagai perilaku yang mungkin muncul |
| Keamanan | Kunci hanya di gateway. Semua pesan, usulan skill, respons LLM dan isi arsip diperlakukan sebagai data. Tidak ada akses shell dari agent |
| Reproduksibilitas | Seed membantu simulasi aturan. Untuk mengulang pilihan model, simpan rekaman tervalidasi. Versi provider yang sama belum menjamin keluaran identik |

**Hal yang belum diputuskan** — Provider, ID model termasuk Astra, harga aktual, aturan reasoning, jumlah dana live dan dukungan hard cap provider. Kandidat, ID dan tarif per 24 Desember 2026 tercatat di `src/first_commit/pricing_catalog.json`. Semua model lewat satu gateway, CosmosIn. Astra adalah `gpt-6.3-astra`. Opus tidak tersedia di sana. Isi pilihan di `.env` sebelum uji berbayar. Pengembangan dengan fixture bisa langsung dimulai.

### Jika model menolak permintaan

Ikuti [SAFEGUARDS.md](SAFEGUARDS.md) untuk semua provider dan fase. Penolakan atau filter menutup keputusan terkait, termasuk jalur retry, pergantian model, delegasi dan eksperimen shadow. Aktivitas lain tetap berjalan. Pisahkan biaya aktual, keputusan cadangan dan penilaian kompetensi. Uji setiap adapter dengan respons sintetis sebelum mode live.

## 3 · Satu keputusan dari awal sampai akhir

```mermaid
flowchart TD
  T[CHRONOS memilih event] --> W[COSMOS membekukan observasi]
  W --> C[CORTEX memeriksa rencana dan AKASHA]
  C -->|Aturan berlaku| V[Validasi aksi]
  C -->|Perlu penalaran| B[AETHER mereservasi biaya]
  B -->|Ditolak| F[Rencana lama atau fallback]
  B -->|Disetujui| P[Gateway API pihak ketiga]
  P --> S[Catat usage dan status tagihan]
  S -->|Respons sah tepat waktu| V
  S -->|Gangguan teknis atau terlambat| F
  S -->|Penolakan, filter atau status ambigu| X[Tutup aksi terkait tanpa eskalasi]
  X --> Y[Rutinitas independen yang aman atau no_op]
  Y --> V
  F --> V
  V --> M[MARKET mengeksekusi perdagangan]
  M --> E[Event log dan laporan kualitas]
  E --> H[CHRONICLE dan ORACLE]
  E -->|Hanya bukti yang memenuhi syarat| R[Bukti model dan reputasi mitra]
  E -->|Semua hasil| T
  R --> T
```

Contoh hari 11 — Pasokan air turun. Nova masih punya rencana aktif, tetapi perubahan pasokan memicu tinjauan. CORTEX memilih aturan yang sudah teruji atau meminta jatah model. Jika API gagal, pasar tetap dibuka. Laporan mencatat keputusan, dana yang tertahan, transaksi dan rumah tangga yang akhirnya memperoleh air. Agent tidak mendapat informasi bahwa produksi akan pulih pada hari 16.

### Kontrak data minimal

| Rekaman | Kolom kunci | Tanggung jawab |
|---|---|---|
| RunManifest | run_id, world_id, parent_id, seed, mode, rules_version, prompt_version | Mengunci kondisi awal dan asal cabang |
| Event | event_id, world_id, day, phase, seq, kind, payload_version, cause_id | Urutan perubahan yang dapat diputar ulang |
| Agent | agent_id, parents, traits, status, plan_id, generation | Identitas bertahan ketika model berganti |
| Decision | decision_id, observation_id, actor_id, source, model_version, action, validity | Membedakan aturan, fixture, replay dan keluaran API |
| Attempt | attempt_id, decision_id, provider_id, pricing_version, reserved, actual, billing_status, outcome | Satu pengiriman dapat ditagih meskipun aksi gagal |
| Outcome | decision_id, event_id, metric, value, evaluated_at | Mengaitkan tindakan dengan akibat yang tertunda |
| Evidence | category, candidate, comparator, sample_set, cost_delta, quality_delta | Dasar izin model per jenis tugas |

Pisahkan data finansial privat dari snapshot dunia. ID internal menghubungkan keduanya tanpa membagikan kredensial. Gunakan penanda keputusan tertunda yang tahan restart sebelum mengirim request. Setelah crash, cek status attempt lama terlebih dahulu. Jangan menjanjikan eksekusi API tepat sekali jika provider tidak mendukung idempotensi.

## 4 · Anggaran sebagai hukum alam

Satu dolar mewakili 1.000.000 Æ. Contoh anggaran 10.000.000 Æ dibagi menjadi 60% kehidupan, 25% riset, 15% cadangan. Credits (₡) membeli barang dan jasa. Aether membatasi hak membelanjakan dana yang sungguh tersedia. Penemuan yang hemat membebaskan alokasi untuk kebutuhan lain. Penemuan itu tidak mencetak uang.

```text
sisa global = batas siklus − biaya final − reservasi aktif dan belum pasti
boleh kirim = biaya maksimum <= minimum sisa global, pool, dunia, run, dan pemilik
hari simulasi per hari nyata = 86.400 / detik per hari simulasi
jatah rata-rata per hari simulasi = jatah kehidupan per hari nyata / hari simulasi per hari nyata
```

Dengan 200.000 Æ kehidupan per hari nyata dan biaya ilustratif 385 Æ per keputusan, perkiraan untuk seluruh kota adalah sebagai berikut.

| Waktu nyata per hari | Hari simulasi per hari nyata | Keputusan per hari simulasi | Jarak rata-rata per agent untuk 10 warga |
|---|---:|---:|---:|
| 1 jam | 24 | 21,65 | 0,46 hari |
| 10 menit | 144 | 3,61 | 2,77 hari |
| 1 menit | 1.440 | 0,36 | 27,72 hari |

Tabel menyatakan kapasitas biaya teoretis. Batas satu keputusan per agent per hari pada MVP tetap berlaku. Angka 385 Æ hanya asumsi. Panggilan panjang, evaluasi dan retry berbayar mengubah hasil. Pada 10 menit per hari, satu eksperimen 30 hari butuh sekitar lima jam nyata jika tanpa jeda. Jatah kehidupan proporsionalnya 41.666 Æ setelah dibulatkan ke bawah.

**Pengaman nyata** — Simpan tarif bertanggal, reservasi sebelum pengiriman, rekonsiliasi saat usage tersedia, tahan status tak pasti, tolak layanan dengan biaya maksimum tak terukur. Jika tersedia, gunakan hard cap provider atau saldo prabayar tanpa isi ulang otomatis. Alarm biaya aplikasi saja tidak menjamin nominal faktur. Satu batas berlaku untuk seluruh fork, termasuk riset, historian dan observasi berbayar.

## 5 · Arsitektur bertahap

- **v0.1** — Satu aplikasi Python dengan modul terpisah. Simpan state dunia di direktori run dan tagihan di database privat global. CLI menjalankan simulasi meskipun koneksi mati.
- **v0.2–v0.4** — Tambahkan perbandingan model, kontrak, memori, skill, dan reproduksi melalui event yang memiliki versi. DNA memengaruhi strategi dan prompt. Bobot model tetap dikelola provider.
- **v0.5–v0.6** — Kelompok dapat mengubah aturan internal. Git menyimpan sejarah tersanitasi. Percabangan menyalin kondisi eksperimen, sementara alokasi live dikelola terpisah.
- **v0.7–v1.0** — Pisahkan gateway dari proses simulasi. ORACLE membaca data melalui API. Evaluasi PostgreSQL untuk banyak penulis bersamaan. Tambahkan antrean eksternal hanya bila hasil pengukuran menunjukkan kebutuhan.

### Mode operasi

| Mode | Sumber keputusan | Akses provider | Gunanya |
|---|---|---|---|
| Fixture | Contoh buatan tangan dan aturan | Tidak | Uji engine dan skenario gagal |
| Replay | Rekaman tervalidasi sesuai versi observasi | Tidak | Audit dan reproduksi |
| Live | Aturan, skill dan API yang diizinkan | Terbatas | Mengukur kualitas serta biaya aktual |
| Shadow | Alternatif pada salinan state | Berbayar bila memakai API | Memperoleh bukti tanpa aksi produksi kedua |

## 6 · Eksperimen yang menjaga visi awal

| Pertanyaan | Perlakuan dan kontrol | Ukuran utama |
|---|---|---|
| Apakah waktu cepat mengubah perilaku? | Seed dan hak Æ per hari simulasi sama pada dua kecepatan, lalu ulangi dengan suplai per hari nyata tetap | Penundaan, skor kebutuhan dan rencana yang kedaluwarsa |
| Apakah kecerdasan bisa disewa? | Agen mandiri vs jasa konsultan dengan anggaran sama | Biaya per kontrak berhasil termasuk komunikasi |
| Apakah bahasa ringkas berkembang? | Dua kelompok dengan biaya pesan berbeda | Token per maksud yang dipahami dan biaya koreksi |
| Apakah teknologi bertahan melewati pendirinya? | Arsipkan penemu, bandingkan akses katalog terbuka dan tertutup | Penggunaan ulang yang terverifikasi, biaya pemulihan |
| Apakah dinasti menguasai energi? | Warisan aset aktif vs nonaktif | Mobilitas antar-generasi, konsentrasi Æ, kebutuhan kelompok terbawah |
| Bagaimana legenda lahir? | Bandingkan rantai cerita, kapsul waktu, dan rekaman asli | Perubahan fakta per generasi, asal tiap klaim |
| Apa yang tersisa ketika sumber energi padam? | Cabang kontrol, pasokan turun 80%, jeda API, dan nol API permanen | Lama layanan bertahan, warga yang kehilangan layanan, transaksi yang tetap tepat |

Catat hipotesis dan ukuran sebelum menjalankan eksperimen. Bandingkan seed berpasangan dan biaya yang sama. Perubahan institusi, agama, bahasa, atau mitos adalah kemungkinan hasil. Jangan menyimpulkan kesadaran dari dialog yang dihasilkan.

## 7 · Cara mengerjakan tiap fase

1. Buka dokumen fase dan pilih satu item bernomor. Tulis uji kegagalan yang mewakili target sebelum mengubah implementasi.
2. Simpan manifest, versi, fixture dan laporan tes. Untuk pengujian berbayar tambahkan biaya aktual dan status rekonsiliasi. Jangan menyimpan kunci atau prompt sensitif dalam repo.
3. Tandai pekerjaan dan uji penerimaan yang lulus. Catat temuan negatif, keputusan yang berubah dan risiko yang tersisa. Gunakan mode fixture bila akses live belum siap.
4. Sebelum mengubah skema, uji satu rekaman lama dengan migrasi. Sebelum memperbesar populasi, ukur porsi warga yang benar-benar memperoleh keputusan dan kualitas layanannya.

**Demo akhir** — Pilih satu keluarga di Pasar Fajar. Telusuri keputusan pertama, biaya, mitra dagang, teknologi yang diwariskan, dan kebijakan yang memengaruhi keturunannya. Buka dua cabang dari hari yang sama. Matikan API di satu cabang. Bandingkan kondisi keluarga itu dengan kontrol, termasuk biaya yang benar-benar dibayar.
