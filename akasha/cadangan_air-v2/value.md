# Nilai skill cadangan_air@2

**Isi gudang saat pasokan normal, berbagi saat krisis.** Penemu h06, royalti 2 ₡ sekali per pengguna.

Dibandingkan dengan `experiments/exp-20261224T155245-live` pada skenario dan seed yang sama. A aturan tetap, B bertanya ke LLM tiap hari, C rencana LLM sampai tujuh hari.

| Skenario | Skor A | Skor B | Skor C | Skor skill | Terburuk A | Terburuk C | Terburuk skill |
|---|---:|---:|---:|---:|---:|---:|---:|
| pasar_fajar_geser (skenario lain) | 284 | 277 | 282 | 292 | 26 | 25 | 27 |
| pasar_fajar_ketat (tempat penemuan) | 285 | 286 | 284 | 297 | 27 | 25 | 28 |

Angka adalah median lima seed.

## Penghematan energi terhadap C

| Komponen | Æ |
|---|---:|
| Biaya C untuk 10 dunia | 29542 |
| Biaya skill di dunia yang sama | 0 |
| Riset, validasi dan pemeliharaan langsung | 0 |
| **Hasil bersih** | **29542** |

Riset langsung nol karena aturan ini ditulis tangan dan diuji tanpa LLM. Bila seluruh biaya eksperimen pembanding (91796 Æ) dibebankan ke skill ini, hasil bersihnya -62254 Æ dan baru impas setelah 32 dunia.

Skill hanya dipakai selama prasyaratnya berlaku. Di luar itu keputusan kembali ke LLM atau aturan tetap.
