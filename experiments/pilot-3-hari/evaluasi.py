"""Evaluasi pilot atas seluruh hari 1..N. Hanya membaca dunia dan ledger.

python evaluasi.py FOLDER_DUNIA LEDGER [--days 72]
"""

import argparse
import sys
from collections import Counter
from pathlib import Path

from first_commit.aether import Ledger
from first_commit.guard import unrecorded
from first_commit.replay import replay
from first_commit.store import RunStore

ANSWERED = {"ok", "invalid", "refused", "filtered"}
BLOCK = 24


def rate(part: int, whole: int) -> float:
    return 100 * part / whole if whole else 0.0


def counts(made: list) -> dict[str, int]:
    return {
        "kesempatan": len(made),
        "dijawab": sum(e.payload["outcome"] in ANSWERED for e in made),
        "sah": sum(e.payload["valid"] for e in made),
        "tertunda": sum(e.payload["outcome"] == "budget_denied" for e in made),
        "teks_panjang": sum(bool(e.payload.get("too_long")) for e in made),
    }


def tally(values) -> str:
    return ", ".join(f"{name} {count}" for name, count in sorted(Counter(values).items())) or "tidak ada"


def describe_block(start: int, end: int, made: list, paid: list[dict]) -> None:
    """Keterangan saja. Tidak ada angka di sini yang menentukan lulus atau gagal."""
    block = counts(made)
    silent = block["kesempatan"] - block["dijawab"] - block["tertunda"]
    cost = sum(b["cost_ae"] or 0 for b in paid)
    chosen = [e.payload for e in made if e.payload["valid"]]
    print(f"hari {start}-{end}")
    print(
        f"  kesempatan {block['kesempatan']}, dijawab {block['dijawab']}, sah {block['sah']}, "
        f"tertunda {block['tertunda']}, tanpa jawaban {silent}, teks panjang {block['teks_panjang']}"
    )
    print(f"  permintaan {len(paid)}, biaya {cost} Æ, rata-rata {cost / len(paid) if paid else 0:.0f} Æ")
    print(f"  tidak sah, menurut alasan: {tally(e.payload['reason'] for e in made if e.payload['outcome'] == 'invalid')}")
    print(f"  tindakan ({len(chosen)} keputusan sah): {tally(c['action']['kind'] for c in chosen)}")
    print(
        f"  keputusan yang mengubah tujuan {sum(bool(c['goal_changes']) for c in chosen)}, "
        f"mengubah catatan {sum(bool(c['note_change']) for c in chosen)}"
    )
    for agent in sorted({e.payload["agent_id"] for e in made}):
        mine = [c for c in chosen if c["agent_id"] == agent]
        turns = sum(e.payload["agent_id"] == agent for e in made)
        print(f"    {agent}: kesempatan {turns}, sah {len(mine)}: {tally(c['action']['kind'] for c in mine)}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("world", type=Path)
    parser.add_argument("ledger", type=Path)
    parser.add_argument("--days", type=int, default=72)
    args = parser.parse_args()

    with RunStore.read_only(args.world / "world.sqlite") as store:
        run_id = store.manifest().run_id
        events = [e for e in store.events() if e.day <= args.days]
        try:
            replay(store)
            replayed = "identik"
        except Exception as error:
            replayed = f"GAGAL {type(error).__name__}: {error}"
    book = Ledger.read_only(args.ledger)
    try:
        standing = book.standing(run_id)
        audit = book.audit()
    finally:
        book.close()

    closed = sorted({e.day for e in events if e.kind == "day_closed"})
    missing = sorted(set(range(1, args.days + 1)) - set(closed))
    made = [e for e in events if e.kind == "decision_made"]
    bills = [e.payload for e in events if e.kind == "attempt_recorded"]
    total = counts(made)
    outcomes = Counter(e.payload["outcome"] for e in made)
    silent = total["kesempatan"] - total["dijawab"] - total["tertunda"]

    sent = {f"{run_id}/{b['attempt_id']}" for b in bills}
    outside = sorted(set(standing) - sent)
    unclear = sorted(a for a, row in standing.items() if row["held_ae"])
    ledger_ae = sum(standing[a]["final_ae"] for a in sent if a in standing)
    world_ae = sum(b["cost_ae"] or 0 for b in bills)
    differ = sorted(
        f"{run_id}/{b['attempt_id']}" for b in bills
        if b["billing_status"] == "settled" and standing.get(f"{run_id}/{b['attempt_id']}", {}).get("final_ae") != b["cost_ae"]
    )

    print(f"dunia {args.world.name}, hari dinilai 1..{args.days}")
    print(f"hari ditutup {len(closed)}/{args.days}, hilang {missing or 'tidak ada'}")
    print(f"kesempatan {total['kesempatan']} dari paling banyak {args.days * 10}")
    print(f"hasil: {dict(sorted(outcomes.items()))}")
    print(f"biaya dunia {world_ae} Æ, ledger {ledger_ae} Æ, di luar hari dinilai {len(outside)}, belum jelas {len(unclear)}")
    print()
    print("statistik deskriptif per 24 hari (keterangan, bukan syarat):")
    for start in range(1, args.days + 1, BLOCK):
        end = min(start + BLOCK - 1, args.days)
        describe_block(
            start,
            end,
            [e for e in made if start <= e.day <= end],
            [e.payload for e in events if e.kind == "attempt_recorded" and start <= e.day <= end],
        )

    checks = [
        ("72 hari ditutup berurutan" if args.days == 72 else f"{args.days} hari ditutup", not missing, f"{len(closed)}"),
        ("jawaban sah >= 90%", rate(total["sah"], total["dijawab"]) >= 90, f"{total['sah']}/{total['dijawab']} = {rate(total['sah'], total['dijawab']):.1f}%"),
        ("tertunda <= 5%", rate(total["tertunda"], total["kesempatan"]) <= 5, f"{total['tertunda']}/{total['kesempatan']} = {rate(total['tertunda'], total['kesempatan']):.1f}%"),
        (
            "teks terlalu panjang <= 2%",
            all("too_long" in e.payload for e in made) and rate(total["teks_panjang"], total["dijawab"]) <= 2,
            f"{total['teks_panjang']}/{total['dijawab']} = {rate(total['teks_panjang'], total['dijawab']):.1f}%"
            + ("" if all("too_long" in e.payload for e in made) else ", tidak terekam"),
        ),
        ("tanpa jawaban <= 5%", rate(silent, total["kesempatan"]) <= 5, f"{silent}/{total['kesempatan']} = {rate(silent, total['kesempatan']):.1f}%"),
        ("audit ledger bersih", not audit, f"{len(audit)} masalah"),
        ("ledger memuat semua permintaan dunia", not unrecorded([args.world.parent], args.ledger), ""),
        ("tidak ada permintaan ganda", len(sent) == len(bills), f"{len(bills)} catatan, {len(sent)} unik"),
        ("tidak ada biaya belum jelas", not unclear, f"{len(unclear)}"),
        ("biaya tiap permintaan cocok", not differ and world_ae == ledger_ae, f"{len(differ)} berbeda, {world_ae} dan {ledger_ae} Æ"),
        ("replay identik", replayed == "identik", replayed),
    ]
    print()
    print(f"syarat lulus, agregat seluruh hari 1..{args.days}:")
    for name, passed, detail in checks:
        print(f"{'LULUS' if passed else 'GAGAL'}  {name}  {detail}")
    return 0 if all(passed for _, passed, _ in checks) else 1


if __name__ == "__main__":
    sys.exit(main())
