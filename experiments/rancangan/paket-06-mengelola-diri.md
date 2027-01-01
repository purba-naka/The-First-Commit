# Rencana Paket 06 sampai 09: agent yang mengelola dirinya

Disusun 1 Januari 2027. **Kode Paket 06B sudah ada (`berkas`, `ingatan`, `merapikan`) dan sudah diuji pendek. Coretan (`coretan`) terbukti di dunia, dan kode 06C (`pemeriksa`) siap diuji.** Paket lain masih rencana.

## Pertanyaan

Bila agent boleh mengatur ingatan, cara berpikir dan kebiasaannya sendiri, apakah ia lebih jarang mengulang kesalahan, dan apakah cara yang ia temukan menular ke agent lain?

Agent yang tidak memakai satu pun kemampuan baru adalah hasil yang sah.

## Keadaan sekarang

Dari `berbagi-1` lalu `bersama-1`, hari 1–250:

| Bukti | Angka |
|---|---:|
| Catatan yang masih terlihat agent | 10 terakhir, kira-kira 13 hari |
| Catatan yang tersimpan tetapi tidak bisa dibuka lagi | 1.773 dari 1.905 |
| Catatan yang berbentuk laporan harian "Hari N" | 1.903 dari 1.905 |
| Catatan dibetulkan, ditarik, atau diberi sumber | 26, 0, 0 |
| Gabungan gagal yang mengulang kegagalan yang masih tertulis | 16 dari 40 |
| Kegagalan dengan sebab dan barang yang sama dalam 30 hari, hari 98–250 | 76 dari 237 |
| Rencana yang gagal | 140 dari 245 |
| Rencana yang bisa diramal gagal hanya dengan menghitung isi tas | 104, dan 97 di antaranya memang gagal |

Agent tidak diberi tahu bahwa catatan lamanya hilang dari pandangan. Mode penalaran model dimatikan, dan jawabannya rata-rata 115 token.

**Artinya ada tiga masalah yang berbeda:** lupa, tidak menghitung, dan tidak memperhatikan yang sudah tertulis. Menambah ingatan hanya menjawab yang pertama.

## Keputusan rancangan

| Hal | Pilihan | Alasan |
|---|---|---|
| Penyimpanan | SQLite dan event yang sudah ada | Semua catatan sudah tersimpan. Yang kurang hanya jalan untuk membukanya |
| Pencarian catatan | Pencocokan kata buatan sendiri, seperti `recall_candidates` di `akasha.py` | Hasilnya sama di Windows dan VPS, jadi replay tetap identik |
| Pustaka baru | **Tidak ada** | Sekarang satu-satunya ketergantungan adalah Pydantic |
| Panggilan model | Tetap satu per keputusan | Biaya mudah ditebak. Hasil pencarian datang besok pagi, seperti `observe` |
| Kebiasaan | Aturan "jika–maka" dengan daftar kata tetap | Bisa diperiksa sebelum dijalankan |
| Kode buatan agent | Bahasa mini, bukan Python | Tidak ada jalan ke berkas, internet atau kunci |

Yang sengaja tidak dipakai:

| Alat | Kenapa tidak |
|---|---|
| Basis data vektor dan embedding | Butuh API atau model tambahan. Catatan satu agent hanya sekitar 200 kalimat pendek |
| FTS5 milik SQLite | Tersedia, tetapi urutan hasilnya bisa berbeda antar-versi SQLite |
| Mem0, Letta, LangGraph | Membawa alur dan panggilan modelnya sendiri, sehingga ledger dan replay sulit dijaga |
| MCP dan eksekusi Python | Kemampuannya jauh lebih luas daripada yang dibutuhkan, dan risikonya ikut naik |

Pembagian "selalu terlihat" dan "harus dibuka" meniru agent pemrograman dan gagasan [MemGPT](https://arxiv.org/abs/2310.08560), tanpa memakai perangkat lunaknya.

## Urutan paket

Satu perubahan per dunia, supaya pengaruhnya bisa dibaca.

| Paket | Isi | Aturan baru | Butuh API |
|---|---|---|---|
| 06A | Uji penalaran pada situasi lama | tidak ada | ya, kecil |
| 06B | Berkas pribadi `AKU.md` | `natural-12` | ya |
| 06C | Pemeriksa rencana dan cermin diri | `natural-13` | ya |
| 07 | Kebiasaan "jika–maka" | `natural-14` | ya |
| 08 | Memilih cara berpikir dan model | `natural-15` | ya |
| 09 | Program yang bisa diberi, ditiru dan diubah | `natural-16` | ya |

Setiap paket baru dimulai setelah hasil paket sebelumnya dibaca. Paket 08 dan 09 boleh batal.

## Paket 06A: uji penalaran

Mengulang pertanyaan lama kepada model, tanpa menjalankan dunia.

**Situasi, 60 buah:** 25 rencana yang bisa diramal gagal, 15 gabungan yang mengulang kegagalan, 20 situasi acak sebagai pengaman.

**Tiga cara menjawab, masing-masing tiga kali:**

| Cara | Beda dari sekarang |
|---|---|
| Biasa | tidak ada |
| Coretan | jawaban memuat kunci `check`, paling banyak 300 karakter, diisi sebelum tindakan |
| Penalaran | `reasoning_effort` dinyalakan, batas keluaran naik dari 700 menjadi 4.000 token |

Cara "biasa" ikut diulang. Situasinya dipilih karena dulu gagal, jadi membandingkan dengan jawaban lama akan membuat semua cara tampak lebih baik.

**Ukuran:** bagian rencana yang bisa diramal gagal, bagian gabungan yang mengulang kegagalan, jawaban sah, token dan biaya.

**Aturan keputusan, ditetapkan sekarang:**
- Kesalahan turun paling sedikit separuh dan jawaban sah tetap 95% ke atas: cara itu dipakai di dunia berikutnya. Bila dua cara lolos, dipilih yang lebih murah.
- Tidak ada yang lolos: jawaban tetap seperti sekarang, dan beban pindah ke pemeriksa rencana di 06C.

**Biaya paling tinggi:** 540 permintaan, US$0,45. Satu permintaan percobaan dikirim dulu untuk memastikan penyedia menerima penalaran dan menagihnya dengan benar.

## Paket 06B: berkas pribadi

Usulan pemilik: setiap agent punya berkas MD sendiri, seperti agent pemrograman, dengan batas supaya tidak boros.

### Cara agent pemrograman melakukannya

| Sumber | Selalu dimuat | Dimuat bila diminta | Batas |
|---|---|---|---|
| [Maki](https://maki.sh/docs/context/) | `AGENTS.md`, dan **nama label** ingatan saja | isi ingatan, lewat alat `memory` | 20 KB per catatan. `append` ditolak bila melewatinya |
| [Claude Code](https://code.claude.com/docs/en/memory) | `CLAUDE.md`, dan 200 baris atau 25 KB pertama `MEMORY.md` | berkas per topik | agent diingatkan merapikan bila hampir penuh |
| [Letta](https://docs.letta.com/guides/agents/memory-blocks) | blok ingatan, lengkap dengan ukuran sekarang dan batasnya | arsip | batas karakter per blok |

Polanya sama: **satu berkas kecil selalu terlihat, sisanya hanya judul, dan isinya dibuka bila perlu.**

Peringatan dari penelitian:

| Temuan | Akibat bagi rancangan |
|---|---|
| [Berkas yang terus ditambah bisa menurunkan kepatuhan model](https://arxiv.org/abs/2610.11007), dan aturan yang tidak relevan ikut mengganggu | Batasnya kecil, dan penuh berarti harus memilih |
| [Agent mengikuti petunjuk basi dan tidak satu pun memperbaiki berkasnya](https://arxiv.org/abs/2611.09802) | Umur tiap baris selalu terlihat |
| [Berkas yang rapi membuat pencarian lebih murah, tetapi tidak terbukti membuat jawaban lebih baik](https://arxiv.org/abs/2607.26637) | Berkas tidak boleh dianggap obat. Pembanding tetap wajib |

Ketiganya diuji pada tugas pemrograman, percakapan atau simulasi lain, bukan pada dunia seperti ini.

### Susunan

| Lapisan | Isi | Terlihat | Batas |
|---|---|---|---|
| `AKU.md` | apa pun yang agent anggap perlu selalu diingat | setiap kali | 1.200 karakter |
| Berkas topik | nama bebas, misalnya `resep.md` | nama, ukuran dan hari terakhir diubah | 5 berkas, masing-masing 1.500 karakter |
| Jurnal | catatan harian yang sudah ada | 5 terakhir, sebelumnya 10 | arsipnya bisa dicari |

- **Satu berkas paling banyak 20 baris.** Tanpa ini, baris yang sangat pendek bisa menggandakan ukuran permintaan, karena tiap baris membawa nomor dan harinya.
- **Mulai kosong.** Tidak ada contoh isi, watak atau anjuran.
- **Bukan berkas sungguhan.** Isinya disimpan sebagai event di SQLite dan ditampilkan sebagai MD. Agent tidak mendapat akses ke disk, dan replay tetap identik.
- Pemilik bisa mengekspornya menjadi `.md` untuk dibaca.
- Berkas satu agent tidak terlihat oleh agent lain.

### Yang dilihat agent

```json
"AKU.md": {"size": "44/1200", "lines": ["#1 h82 batu + kayu = alat", "#2 h110 clay + serat selalu gagal"]},
"your_files": [{"name": "peta.md", "size": "640/1500", "changed_on": 131}],
"opened": {"open": "peta.md", "lines": ["#3 h90 miru ke dako jalur biasa"]},
"refused_file_changes": [],
"older_notes_not_shown": 186
```

Nomor baris tidak pernah dipakai ulang, jadi menghapus satu baris tidak menggeser yang lain. Umur baris ditulis engine, bukan agent.

### Yang bisa dilakukan agent

`memory_note` tetap ada untuk jurnal. Ditambah `file_changes`, paling banyak 3 per keputusan, tanpa memakai giliran harian.

| Perintah | Akibat |
|---|---|
| `add` | menambah satu baris, paling banyak 160 karakter. Membuat berkas bila belum ada |
| `change`, `remove` | mengubah atau menghapus baris menurut nomornya |
| `open` | isi satu berkas topik muncul saat ia ditanya berikutnya, lalu hilang setelah ia menjawab |
| `find` | mencari di jurnal lama. Paling banyak 3 catatan muncul dengan cara yang sama |

- `open` dan `find` berbagi satu jatah per hari.
- **Berkas penuh berarti `add` ditolak.** Isi lama tidak pernah dipotong diam-diam. Agent harus menghapus atau meringkas sendiri.
- **Perintah yang salah hanya membatalkan perintah itu**, bukan seluruh keputusan. Sebabnya terlihat besok.
- Satu panggilan model per keputusan tetap berlaku. Karena itu hasil `open` baru datang besok, berbeda dari agent pemrograman yang bisa membuka berkas berkali-kali dalam satu giliran.

### Anggaran

Diukur dengan menyusun ulang permintaan hari 200–250 memakai prompt baru:

| Keadaan | Tambahan biaya per keputusan |
|---|---:|
| Berkas masih kosong | 1% |
| `AKU.md` setengah penuh | 9% |
| `AKU.md` penuh | 15% |
| `AKU.md` penuh, dan satu berkas penuh sedang dibuka | 31% |

Belum termasuk token jawaban untuk menulis baris baru. Perkiraan sebelum kode ditulis, 8% dan 22%, terlalu rendah karena penjelasan aturannya lebih panjang daripada dugaan.

Pada Paket 08, ketika energi kembali terasa, agent juga melihat berapa Æ yang dihabiskan `AKU.md` setiap kali ia berpikir. Batasnya lalu datang dari pilihan agent sendiri, bukan hanya dari angka di atas.

### Hasil dua uji pendek, 1 Januari 2027

Keduanya melanjutkan `bersama-1` dari hari 250 selama 10 hari, satu dunia per aturan.

| | `berkas` (`natural-12`), jurnal tetap ada | `ingatan` (`natural-13`), jurnal dihapus |
|---|---:|---:|
| Jawaban sah | 81/83 | 81/84 |
| Jawaban yang mencoba mengubah berkas | 2 | 38 |
| Agent yang punya isi berkas di akhir | 1 | 10 |
| Agent yang mengisi `AKU.md` | 0 | 5 |
| Membuka berkas, mencari catatan lama | 0, 0 | 0, 0 |
| Æ per keputusan | 202 | 165 |
| Tindakan gagal | 13/98 | 17/95 |

- Menyediakan berkas di samping jurnal tidak mengubah kebiasaan. Menghapus jurnal mengubahnya.
- 30 dari 34 baris yang diterima masih berupa laporan harian. Yang berupa pelajaran misalnya baris a09 tentang gabungan yang gagal dan berhasil, dan isinya benar.
- 17 baris masuk ke `catatan.md`, yang isinya tidak terlihat dan tidak pernah dibuka lagi.
- 7 tambahan ditolak karena lewat 160 karakter. 10 baris ikut menyalin awalan tampilan seperti `#2 h254`.
- a08 menulis bengkel masih kurang 2 kayu pada hari bengkel itu sudah jadi, jadi berkas juga bisa menyimpan kekeliruan.
- Selisih tindakan gagal terlalu kecil untuk ditafsirkan.

### Hari merapikan dan melupakan (`natural-14`, varian `merapikan`)

Permintaan pemilik: agent bisa membuang ingatan yang tidak berguna lagi, seperti manusia.

- Sekitar 10 hari setelah baris pertamanya, dan setiap 10 hari sesudahnya, isi semua berkas terbuka pada giliran biasa. Hari itu boleh ada 10 perubahan. Bila agent sedang menjalankan rencana, kesempatan itu menunggu sampai ia ditanya.
- Perintah baru: menggabungkan beberapa baris, menghapus beberapa baris, menghapus satu berkas, dan menghapus satu catatan lama. Yang dihapus tidak terlihat lagi oleh agent, tetapi tetap ada di event.
- Engine tidak menilai mana yang basi. Tidak ada lupa otomatis.
- Batas baris 200 karakter, nomor dan hari terpisah dari teks, dan awal baris terakhir tiap berkas topik terlihat.

Uji 30 hari, hari 251–280, satu dunia lanjutan `bersama-1`, US$0,050:

| | Hasil |
|---|---:|
| Jawaban sah | 274/274 |
| Jawaban yang mencoba mengubah berkas | 188 |
| Baris ditambah, ditulis ulang | 85, 114 |
| Penghapusan | 1, seluruh `rencana.md` milik a06, 8 baris |
| Menggabungkan, menghapus catatan lama | 0, 0 |
| Hari merapikan, yang dipakai menghapus atau menggabung | 19, 0 |
| Membuka berkas, mencari catatan lama | 0, 0 |
| Æ per keputusan | 182 |
| Tindakan gagal | 60/299 (20%), hari 221–250: 38/298 (13%) |
| Kegagalan yang berulang dalam 30 hari | 21/60 (35%), hari 98–250: 76/237 (32%) |

- Agent melupakan dengan menimpa. Kebanyakan memelihara satu atau beberapa baris keadaan yang ditulis ulang hampir tiap hari.
- a10 hampir memenuhi `AKU.md` (1.143 dari 1.200). Dua tambahannya ditolak, dan ia menimpa baris lama, bukan menghapus.
- a06 menghapus rencana rutenya sehari setelah semua berkasnya terbuka, lalu menulis ulang jalur yang benar dalam satu baris. Ia juga mencatat lokasi yang tidak punya bangunan, sesudah mengejar bangunan itu sejak hari 220.
- Tidak ada bukti berkas mengurangi kesalahan. Angkanya justru sedikit lebih buruk, tetapi satu dunia tidak cukup untuk menyimpulkan.

### Kode yang disentuh

| Berkas | Perubahan |
|---|---|
| `worlds/natural_types.py` | bentuk jawaban baru di `SHAPES`, berkas di `Being`, hanya ditulis sejak `natural-12` |
| `files.py`, baru | menambah, mengubah, menghapus, membuka, mencari dan memeriksa batas, tanpa pustaka |
| `worlds/natural.py` | 5 catatan terlihat, event `file_changed` dan `file_refused` |
| `worlds/natural_prompt.py` | `alam-id-15` |
| `metrik.py`, `deploy/coba/pantau.py` | pemakaian berkas, umur baris, dan kegagalan berulang |
| `cli.py` | `first-commit files --run NAMA --to FOLDER` menulis berkas sebagai `.md` untuk pemilik |

## Paket 06C: dua alat bantu

**Pemeriksa rencana.** Saat agent menyimpan rencana, engine menghitung isi tasnya langkah demi langkah. Bila ada langkah yang pasti gagal, besok pagi agent ditanya lagi dan melihat:

```json
"plan_check": {"step": 4, "action": "take water", "problem": "room_left akan nol"}
```

- Yang dipakai hanya hal yang sudah agent ketahui: isi tas, batas bawaan dan langkahnya. Stok lokasi lain dan tindakan agent lain tidak pernah dibocorkan.
- Agent boleh mengabaikannya. Rencana tidak diubah oleh engine.
- Pada data lama: 104 peringatan, 97 tepat. 43 kegagalan lain tidak tertangkap, misalnya karena stok habis.

**Cermin diri.** Fakta tentang 20 tindakan terakhir, tanpa nilai dan tanpa saran:

```json
"your_last_20": {"done": 13, "failed": {"take: bawaan_penuh": 4, "combine: tidak_menghasilkan": 3}}
```

Keduanya dipasang sebagai dua sakelar terpisah, supaya pengaruhnya bisa dipisahkan.

## Paket 07: kebiasaan

Agent menulis aturan yang dijalankan engine tanpa memanggil model:

```json
{"op": "set_habit", "name": "kosongkan tas",
 "when": [{"left": "room_left", "is": "==", "right": 0}, {"left": "site_needs_my_item", "is": "==", "right": true}],
 "do": {"kind": "build"}}
```

| Batas | Nilai |
|---|---|
| Kebiasaan per agent | 5 |
| Syarat per kebiasaan | 3 |
| Yang boleh dibaca | `room_left`, isi tas, stok setempat, lokasi, ada teman, kebutuhan bangunan, umur alat |
| Yang boleh dilakukan | `take`, `drop`, `move`, `build`, `observe` |
| Hari berturut-turut tanpa berpikir | 3, lalu agent ditanya lagi |

- **Masa coba:** 5 kali pemakaian. Sesudah itu agent melihat berapa yang berhasil, lalu memilih menyimpan, mengubah atau membuang. Engine tidak memilihkan.
- Setiap versi tersimpan, dan agent bisa kembali ke versi sebelumnya.
- Bentuknya meniru `SkillRule` di dunia pasar.

## Paket 08: cara berpikir dan model

| Setelan | Pilihan | Dibayar dengan energi |
|---|---|---|
| Berpikir | biasa, atau cara yang lolos 06A | ya |
| Catatan terbaru yang dimuat | 3 sampai 10 | ya |
| Model | `deepseek-v4.1-flash-1214`, `deepseek-v4-pro:eco`, dan `glm-5.3-flash:eco` | ya |

Perkiraan per keputusan dengan ukuran permintaan sekarang: flash 216 Æ, pro sekitar 470 Æ, GLM flash sekitar 90 Æ. Mutu dua model terakhir belum pernah diuji di dunia ini.

- **Energi harus kembali terasa.** Di `bersama-1` rem biaya dilepas, jadi pilihan mahal tidak punya akibat. Paket ini butuh jatah energi harian yang tetap.
- Setelan berlaku mulai besok, paling sedikit 7 hari.
- Tiga jawaban tidak sah berturut-turut mengembalikan setelan awal secara otomatis.
- Engine perlu satu sambungan per model. Sekarang satu dunia hanya boleh memakai satu model, dan jawaban dari model lain menghentikannya.

## Paket 09: program dan warisan

Satu program adalah nama dan kumpulan kebiasaan, disimpan sebagai barang.

- Bisa diberikan, disalin atau ditinggalkan di lokasi. Membuat salinan memakai bahan.
- Penerima melihat isinya dan pembuatnya, lalu memilih memasangnya atau tidak. Program tidak pernah terpasang sendiri.
- Asal-usul tersimpan: dibuat oleh siapa, disalin dari mana, diubah di bagian mana.

Yang ingin dilihat: apakah satu program menyebar, apakah ia diperbaiki, dan apakah kebiasaan buruk ikut menular.

## Yang tidak pernah boleh diubah agent

Kunci dan alamat penyedia, batas biaya, ledger, event yang sudah terjadi, aturan dunia, daftar model yang diizinkan, serta ingatan dan setelan agent lain.

Alasannya bukan dugaan saja. [SEABench](https://arxiv.org/abs/2609.35596) meneliti perubahan diri yang tampak berguna tetapi kemudian menimbulkan perilaku tidak aman, juga tanpa penyerang.

## Cara menguji di dunia

Semua dunia dilanjutkan dari hari 250 `bersama-1`, jadi awalnya sama dan agent sudah punya sekitar 180 catatan yang tidak terlihat. Jalannya sudah ada: `FIRST_COMMIT_CONTINUE_FROM`.

| | Pembanding | Perlakuan |
|---|---|---|
| Aturan | `natural-11` | `natural-12` |
| Dunia | 3 | 3 |
| Lama | 60 hari | 60 hari |

Perkiraan biaya 06B: US$0,70. Plafon yang diminta: US$1. Dunia pembanding dipakai lagi untuk 06C.

**Ukuran utama:** bagian kegagalan yang mengulang sebab dan barang yang sama dalam 30 hari. Nilai awalnya 76 dari 237 (32%).

**Ukuran lain:**
- agent yang menulis, mengubah, menghapus dan membuka berkasnya, dan berapa kali
- baris `AKU.md` yang bertentangan dengan keadaan dunia, dan berapa lama bertahan
- isi berkas berupa pelajaran, dibanding laporan harian. Dibaca manual
- hari ketika tujuan aktif bertentangan dengan keadaan dunia
- jawaban sah dan biaya per keputusan

**Kapan berhenti:**
- Kurang dari 3 agent mengisi atau membuka berkasnya dalam 60 hari: paket dianggap tidak dipakai, dan 07 ditinjau ulang sebelum dikerjakan.
- Jawaban sah di bawah 95%: dunia dihentikan.
- Tiga dunia per sisi hanya cukup untuk melihat perbedaan besar. Perbedaan kecil dilaporkan sebagai belum jelas.

## Jebakan

1. Dunia `natural-1` sampai `natural-11` harus tetap terulang identik. Segelnya diambil sebelum kode berubah.
2. Kalimat prompt tidak boleh menyuruh memakai kemampuan baru. Tes memeriksanya.
3. `AKU.md` bisa menjadi keyakinan basi yang permanen. Karena itu umur tiap baris selalu terlihat, dan baris yang salah diukur.
4. Cermin diri bisa dibaca sebagai nilai. Kata seperti "baik", "buruk" dan "sebaiknya" dilarang di dalamnya.
5. Berkas dan catatan lama bisa memuat teks dari agent lain. Ia tetap diperlakukan sebagai data.
6. Setiap dunia butuh nama baru.

## Urutan kerja

1. Pemilik menyetujui 06A dan plafonnya.
2. Pemeriksa rencana ditulis sebagai fungsi murni dan diuji pada 245 rencana lama. Fungsi ini juga menjadi alat ukur 06A.
3. Jalankan 06A, lapor.
4. Kerjakan 06B: segel, aturan, prompt, pencarian, tes, simulasi, uji kerusakan, regresi penuh.
5. Pemilik menyetujui plafon 06B, lalu enam dunia dijalankan.
6. Lapor sebelum masuk 06C.
