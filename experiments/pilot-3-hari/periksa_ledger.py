"""Pemeriksaan ledger untuk latihan 4 dan 6, serta pemantauan biaya. Hanya membaca.

python periksa_ledger.py LEDGER [--tahap lihat|sebelum|buka] [--kiriman N]

  lihat    tampilkan keadaan, tanpa kesimpulan
  sebelum  boleh memulai latihan 6 bila tidak ada penghentian, biaya belum jelas, anomali terbuka atau masalah audit
  buka     boleh membuka kembali bila penghentian masih tepat milik latihan, tidak ada masalah baru,
           dan jumlah transaksi sama dengan --kiriman yang dicatat saat penghentian

Kode keluar 0 bukan bukti siap. Baca setiap baris alasannya.
"""

import argparse
import sys
from pathlib import Path

from first_commit.aether import Ledger, LedgerError

DRILL = "latihan"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("ledger", type=Path)
    parser.add_argument("--tahap", choices=["lihat", "sebelum", "buka"], default="lihat")
    parser.add_argument("--kiriman", type=int, help="jumlah transaksi yang dicatat saat stop-paid")
    args = parser.parse_args()
    try:
        book = Ledger.read_only(args.ledger)
    except LedgerError as error:
        print(f"JANGAN  {error}")
        return 1
    try:
        statement, audit, pending = book.statement(), book.audit(), book.pending()
        stop, room = book.stop_reason, book.capacity()
    finally:
        book.close()
    opened = [a for a in statement["anomalies"] if a["resolution"] is None]
    final = sum(c["final_ae"] for c in statement["cycles"])
    held = sum(c["held_ae"] for c in statement["cycles"])
    print(f"ledger        {args.ledger} ({statement['kind']})")
    print(f"penghentian   {stop!r}" if stop else "penghentian   tidak ada")
    print(f"transaksi     {len(statement['attempts'])}")
    print(f"biaya         final {final} Æ (${final / 1_000_000:.6f}), ditahan {held} Æ (${held / 1_000_000:.6f})")
    for pool in (room or {}).get("pools", []):
        print(f"pool {pool['pool']:<8} sudah dilepas {pool['released_ae']} Æ, bisa dipakai {pool['usable_ae']} Æ")
    print(f"belum jelas   {len(pending)}" + (f": {', '.join(pending)}" if pending else ""))
    print(f"anomali       {len(opened)} terbuka")
    for a in opened:
        print(f"  anomali {a['anomaly_id']} {a['kind']} · {a['attempt_id'] or '-'} · {a['detail']}")
    print(f"audit         {'bersih' if not audit else '; '.join(audit[:3])}")
    if args.tahap == "lihat":
        return 0

    reasons = [f"{len(pending)} biaya belum jelas"] * bool(pending)
    reasons += [f"{len(opened)} anomali terbuka"] * bool(opened)
    reasons += ["audit ledger tidak bersih"] * bool(audit)
    if args.tahap == "sebelum" and stop:
        reasons.append(f"sudah ada penghentian {stop!r}, latihan ditunda dan penghentian itu dibiarkan")
    if args.tahap == "buka":
        if stop != DRILL:
            reasons.append("tidak ada penghentian" if stop is None else f"penghentian {stop!r} bukan milik latihan, jangan dibuka")
        if args.kiriman is None:
            reasons.append("--kiriman belum diisi dengan jumlah transaksi saat penghentian")
        elif args.kiriman != len(statement["attempts"]):
            reasons.append(f"transaksi berubah dari {args.kiriman} menjadi {len(statement['attempts'])} selama penghentian")
    for reason in reasons:
        print(f"JANGAN  {reason}")
    if reasons:
        return 1
    print("AMAN    " + ("latihan 6 boleh dimulai" if args.tahap == "sebelum" else "boleh allow-paid tanpa --note"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
