# Uji pengamat dan kontrol · natural-s42-2a7eb862

Sumber keputusan: contoh sintetis `natural_observe_demo`. Hasil ini menguji mesin, bukan perilaku model.

## Pengamat tidak boleh mengubah dunia

Dibandingkan dengan run tanpa pengamat: payload final, antrean dan undian, keputusan, event semantik, sisa energi, biaya sintetis, state akhir. Ada 217 keputusan.
Yang dikecualikan karena tidak deterministik: run_id di manifest, created_at, waktu tulis event (recorded_at), nama folder.

| Perlakuan | Hasil | Kesalahan pengamat yang tercatat |
|---|---|---|
| pengamat hidup | identik | tidak ada |
| teks laporan diubah | identik | tidak ada |
| laporan gagal ditulis | identik | hari 30: OSError |

## Kontrol sensitivitas

Satu masukan diubah pada salinan terpisah. Perbedaan di sini wajar dan tidak dimasukkan ke prompt dunia mana pun.

| Perubahan | Payload berbeda | Keputusan berbeda | Kesempatan yang hanya ada di satu dunia |
|---|---:|---:|---:|
| posisi awal diundi ulang | 217 | 95 dari 185 | 77 |
| urutan opsi dibalik | 217 | 0 dari 217 | 0 |

Generator contoh tidak membaca urutan opsi, jadi membalik opsi mengubah payload tanpa mengubah keputusan. Pada LLM keputusan bisa berubah, dan itu perlu diukur sebelum membaca pilihan sebagai kecenderungan.
