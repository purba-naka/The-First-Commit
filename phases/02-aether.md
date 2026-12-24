# 02 · AETHER · Buku biaya dan hak energi

**The First Commit · v0.1 · PR 03**  
[Master plan](../MASTER_PLAN.md) · [Aturan MVP](../PLAN.md) · [← Fase 01](01-pasar.md) · [Fase 03 →](03-api.md)

## Target demo

**Reservasi membatasi seluruh panggilan dan timeline.** Lindungi biaya nyata sebelum menambahkan provider. Gunakan gateway palsu yang dapat mensimulasikan tagihan meleset, timeout, serta koneksi putus.

**Bekal dari fase 01** — Sepuluh rumah tangga menghadapi kekurangan air.

## Aturan implementasi

Satu Æ sama dengan 0,000001 USD. Catat uang dengan Decimal lalu bulatkan reservasi ke atas dalam Æ. Satu transaksi di database privat mencatat reservasi global beserta alokasi pool, run, dunia, dan pemilik. Ini batas bertingkat atas pengeluaran yang sama. Ledger simulasi hanya memproyeksikan hak yang masih tersedia.

## Urutan pekerjaan

- [x] **02.1** Buat tabel cycles, allocations, reservations, settlements dan price_versions. Kunci unik attempt_id dan ID tagihan provider bila tersedia. Pisahkan basis data uji dari billing nyata.
- [x] **02.2** Validasi harga input tanpa diskon, output ditagih termasuk reasoning sesuai kontrak provider dan biaya tetap. Tolak model yang tidak memiliki batas biaya yang dapat dihitung.
- [x] **02.3** Implementasikan reserve → sent → settled atau unknown. Release hanya jika pasti tidak ditagih. Setelah timeout tahan dana sampai rekonsiliasi. Settlement ganda harus idempoten.
- [x] **02.4** Sediakan kill switch dan pelaporan sisa global, saldo tersedia, reservasi dan selisih faktur. Saat ganti siklus, kewajiban lama tetap melekat pada siklus asal.

## Uji penerimaan

- [x] **T02.1** Dua permintaan masing-masing 700 Æ bersamaan dengan saldo 1.000 Æ → satu lolos. Tagihan aktual 450 Æ menyisakan 550 Æ.
- [x] **T02.2** Timeout setelah kirim lalu restart → tidak ada retry atau pelepasan dana otomatis. Settlement terlambat hanya dihitung sekali.
- [x] **T02.3** Harga berubah, biaya melewati reservasi, atau metering hilang → hentikan kiriman baru dan tandai anomali. Restore snapshot tidak menambah saldo nyata.
- [x] **T02.4** [Safeguard](../SAFEGUARDS.md) · Penolakan berbiaya 80 Æ dari reservasi 500 Æ → bebaskan 420 Æ, catat 80 Æ sekali. Jika biaya belum jelas, tahan reservasi.

## Bukti selesai

Lampirkan tabel rekonsiliasi per attempt dan tes transaksi bersamaan. Tidak boleh ada jalur provider yang dapat melewati reserve. Pemakaian fixture harus bernilai nol pada ledger nyata.

## Catatan pelaksanaan

- Semua pengiriman melewati `gateway.py`: reservasi, tanda terkirim, kirim, lalu selesaikan atau tahan. Mode fixture memakai jalur yang sama dengan ledger sintetis `billing-fixture.sqlite` di tiap run. Ledger nyata berada di `private/billing.sqlite` dan menolak dibuka sebagai ledger contoh.
- Satu Æ sama dengan satu token pada tarif 1 USD per juta token. Reservasi memakai tarif masukan tertinggi, termasuk biaya tulis cache dan tarif jam sibuk.
- **Hasil baru `budget_denied`** — Penolakan karena saldo, batas panggilan atau stop-paid bukan penolakan keselamatan. Keputusan tidak ditutup dan dihitung sebagai keputusan tertunda. Agent yang paling lama menunggu dilayani lebih dahulu.
- Anomali (tarif berubah, biaya melewati reservasi, usage hilang, tagihan bertentangan, tagihan setelah dana dilepas) menghentikan pengiriman baru. `first-commit allow-paid --note` membukanya setelah diperiksa.
- Setiap perubahan status dicatat di log transisi. `first-commit billing` menampilkan rekonsiliasi per attempt dan mencocokkan saldo dengan log itu.
- **Batas saat ini** — Belum ada panggilan nyata. Diskon DeepSeek di luar jam sibuk belum dihitung saat penyelesaian, jadi biayanya akan tercatat lebih tinggi daripada faktur sampai adapter PR 04 menanganinya.

**Berikutnya** — [03 · CORTEX · Keputusan API pertama](03-api.md)
