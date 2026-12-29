"""Lampiran biaya dan statistik pilot. Hanya membaca, tidak menentukan kelulusan.

python lampiran.py FOLDER_DUNIA LEDGER [--days 72]

Hasil resmi tetap keluaran evaluasi.py dari commit penguncian. Lampiran ini menerangkan angka biaya
per ID dan menambah statistik deskriptif. Kedua database dibuka dengan mode=ro.
"""

import argparse
import json
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path

from first_commit.worlds.natural_types import BEINGS

BLOCK = 24
ANSWERED = {"ok", "invalid", "refused", "filtered"}
TROUBLE = ("rate_limited", "unavailable", "unknown")
HANGING = ("reserved", "sent", "unknown")
NONE = "data tidak tersedia"
PROBLEMS = {
    "berbeda": "berbeda nominal",
    "hilang": "hilang dari ledger",
    "salah_run": "run, dunia, keputusan atau individu tidak cocok",
    "tanpa_bukti": "status akhir tidak didukung riwayat ledger",
    "ganda_dunia": "ganda di event dunia",
}


class Unreadable(Exception):
    pass


def connect(path: Path) -> sqlite3.Connection:
    if not path.is_file():
        raise Unreadable(f"{path} tidak ada")
    db = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    return db


def load_world(folder: Path) -> tuple[dict, list[tuple[dict, str]]]:
    db = connect(folder / "world.sqlite")
    try:
        manifest = json.loads(db.execute("SELECT value FROM meta WHERE key = 'manifest'").fetchone()[0])
        events = [(json.loads(r["body"]), r["recorded_at"]) for r in db.execute("SELECT body, recorded_at FROM events ORDER BY seq")]
    finally:
        db.close()
    return manifest, events


def load_ledger(path: Path) -> tuple[str, dict[str, dict]]:
    db = connect(path)
    try:
        kind = db.execute("SELECT value FROM control WHERE key = 'kind'").fetchone()[0]
        rows = {
            r["attempt_id"]: {**dict(r), "history": []}
            for r in db.execute(
                "SELECT r.*, s.actual_ae, s.provider_bill_id, s.settled_at "
                "FROM reservations r LEFT JOIN settlements s USING (attempt_id) ORDER BY r.rowid"
            )
        }
        for t in db.execute("SELECT attempt_id, at, status, final_ae, detail FROM transitions ORDER BY seq"):
            if t["attempt_id"] in rows:
                rows[t["attempt_id"]]["history"].append(dict(t))
    finally:
        db.close()
    return kind, rows


def proven(row: dict) -> bool:
    """Riwayat ledger harus memuat ketidakpastian, lalu berakhir pada status dan nominal yang sama dengan tabel."""
    history = row["history"]
    if not history or "unknown" not in [t["status"] for t in history[:-1]]:
        return False
    last = history[-1]
    if (last["status"], last["final_ae"]) != (row["status"], row["actual_ae"] or 0):
        return False
    return bool(last["detail"]) if row["status"] == "released" else row["actual_ae"] is not None


def classify(run: str, world: str, events: list[tuple[dict, str]], ledger: dict[str, dict]) -> tuple[list[dict], list[dict]]:
    """Satu baris per ID permintaan di dunia, lalu baris ledger run ini yang tidak dikenal dunia."""
    seen: dict[str, list[tuple[dict, str]]] = defaultdict(list)
    for event, at in events:
        if event["kind"] == "attempt_recorded":
            seen[event["payload"]["attempt_id"]].append((event, at))
    used, found = set(), []
    for attempt, entries in seen.items():
        event, at = entries[0]
        p, lid = event["payload"], f"{run}/{attempt}"
        row = ledger.get(lid)
        elsewhere = [
            r for r in ledger.values()
            if r["world_id"] == world and r["attempt_id"].rpartition("/")[2] == attempt
            and (r["run_id"] != run or not r["attempt_id"].startswith(f"{run}/"))
        ]
        item = {
            "id": lid, "day": event["day"], "agent": p["owner_id"], "decision": p["decision_id"], "at": at,
            "then": p["billing_status"], "historical": p["cost_ae"], "reserved": p["reserved_ae"],
            "count": len(entries), "row": row if row and (
                row["run_id"], row["world_id"], row["decision_id"], row["owner_id"]
            ) == (run, world, p["decision_id"], f"{world}/{p['owner_id']}") else None,
            "elsewhere": elsewhere or ([row] if row else []),
        }
        if len(entries) > 1:
            item["kind"] = "ganda_dunia"
        elif item["row"] is None:
            item["kind"] = "salah_run" if row or elsewhere else "hilang"
        else:
            status, final, then = row["status"], row["actual_ae"], p["cost_ae"]
            if then is not None:
                item["kind"] = "cocok" if (status, final) == ("settled", then) or (status == "released" and then == 0) else "berbeda"
            elif status in HANGING:
                item["kind"] = "menggantung"
            elif not proven(row):
                item["kind"] = "tanpa_bukti"
            else:
                item["kind"] = "susulan_dibayar" if status == "settled" else "dibebaskan"
        used |= {r["attempt_id"] for r in ([row] if row else []) + elsewhere}
        found.append(item)
    decisions = {i["decision"] for i in found}
    extra = [
        {**r, "kind": "ganda_ledger" if r["decision_id"] in decisions else "tak_terpetakan"}
        for lid, r in ledger.items()
        if lid not in used and (r["run_id"] == run or lid.startswith(f"{run}/"))
    ]
    return found, extra


def final_of(item: dict) -> int:
    return (item["row"] or {}).get("actual_ae") or 0


def money(ae: int) -> str:
    return f"{ae} Æ (${ae / 1_000_000:.6f})"


def costs(run: str, kind: str, items: list[dict], extra: list[dict], days: int) -> list[str]:
    inside = [i for i in items if 1 <= i["day"] <= days]
    outside = [i for i in items if not 1 <= i["day"] <= days]
    by = defaultdict(list)
    for i in inside:
        by[i["kind"]].append(i)
    unique = [i for i in inside if i["kind"] != "ganda_dunia"]
    known = [i for i in unique if i["historical"] is not None]
    lines = [f"1. Biaya yang diketahui saat event dicatat (hari 1..{days})"]
    zero = [i for i in known if i["historical"] == 0]
    lines.append(f"   {len(known)} transaksi, {money(sum(i['historical'] for i in known))}")
    lines.append(f"   di antaranya bernilai nol yang sah: {len(zero)} (dilepas sebelum terkirim, status {', '.join(sorted({i['then'] for i in zero})) or '-'})")

    lines.append("2. Biaya yang belum diketahui saat dicatat")
    paid, freed, hanging = by["susulan_dibayar"], by["dibebaskan"], by["menggantung"]
    lines.append(f"   dibayar susulan: {len(paid)} transaksi, {money(sum(final_of(i) for i in paid))}")
    for i in paid:
        r = i["row"]
        lines.append(
            f"     {i['id']} hari {i['day']}: ditahan {i['reserved']} Æ saat dicatat {i['at']}, final {r['actual_ae']} Æ, "
            f"id tagihan tercatat {r['provider_bill_id'] or 'tidak ada'}, diselesaikan {r['settled_at']}"
        )
    lines.append(f"   dibebaskan dengan bukti: {len(freed)} transaksi, 0 Æ")
    for i in freed:
        lines.append(f"     {i['id']} hari {i['day']}: bukti {i['row']['history'][-1]['detail']!r}")
    held = sum(i["row"]["reserved_ae"] for i in hanging)
    lines.append(f"   masih menggantung: {len(hanging)} transaksi, ditahan {held} Æ, nilainya belum diketahui (bukan nol)")
    for i in hanging:
        lines.append(f"     {i['id']} hari {i['day']}: status {i['row']['status']}, ditahan {i['row']['reserved_ae']} Æ")

    lines.append("3. Masalah pencocokan per ID")
    for name, label in PROBLEMS.items():
        lines.append(f"   {label}: {len(by[name])}")
        for i in by[name]:
            row, other = i["row"], ", ".join(f"{r['attempt_id']} (run {r['run_id']}, {r['owner_id']})" for r in i["elsewhere"])
            ledger_text = f"{row['status']} {row['actual_ae'] if row['actual_ae'] is not None else '-'} Æ" if row else other or "tidak ada"
            then = "belum diketahui" if i["historical"] is None else f"{i['historical']} Æ"
            lines.append(f"     {i['id']} hari {i['day']}: dunia {then} ×{i['count']}, ledger {ledger_text}")
    double = [r for r in extra if r["kind"] == "ganda_ledger"]
    loose = [r for r in extra if r["kind"] == "tak_terpetakan"]
    for label, rows in (("ganda di ledger (keputusan sama, ID lain)", double), ("di ledger tetapi belum dapat dipetakan ke hari", loose)):
        lines.append(f"   {label}: {len(rows)}, final {sum(r['actual_ae'] or 0 for r in rows)} Æ")
        lines += [f"     {r['attempt_id']}: {r['status']} {r['actual_ae'] if r['actual_ae'] is not None else '-'} Æ" for r in rows]
    outside_final = sum(final_of(i) for i in outside)
    lines.append(f"   di luar hari 1..{days}: {len(outside)} transaksi, final {outside_final} Æ (tidak dinilai)")
    lines += [f"     {i['id']} hari {i['day']}: {i['kind']}" for i in outside]

    lines.append("4. Total")
    final = sum(final_of(i) for i in unique)
    history = sum(i["historical"] for i in known)
    explained = sum(final_of(i) for i in paid)
    loose_ids = [i for i in unique if i["kind"] in ("berbeda", "hilang", "salah_run", "tanpa_bukti")]
    gaps = [final_of(i) - (i["historical"] or 0) for i in loose_ids]
    lines.append(f"   ledger final hari 1..{days}: {money(final)}")
    lines.append(f"   dunia saat dicatat: {money(history)}")
    lines.append(f"   selisih {final - history} Æ, terjelaskan sebagai biaya susulan {explained} Æ")
    unknown = len(hanging) + sum(i["historical"] is None and i["row"] is None for i in loose_ids)
    lines.append(
        f"   belum terjelaskan: bersih {final - history - explained} Æ, mutlak per ID {sum(abs(g) for g in gaps)} Æ dari {len(loose_ids)} ID"
        + (f", ditambah {unknown} transaksi bernilai belum diketahui" if unknown else "")
    )
    if by["ganda_dunia"]:
        lines.append(f"   ganda di event dunia tidak dimasukkan ke angka di atas: {len(by['ganda_dunia'])} ID")
    ledger_run = sum(r["actual_ae"] or 0 for r in [*(i["row"] for i in items if i["row"]), *extra])
    parts = final + sum(final_of(i) for i in by["ganda_dunia"]) + outside_final + sum(r["actual_ae"] or 0 for r in extra)
    lines.append(
        f"   seluruh run {run} di ledger: {money(ledger_run)} = hari dinilai + ganda dunia + luar jendela + ledger tanpa pasangan"
        + ("" if parts == ledger_run else f" (TIDAK SAMA, rincian {parts} Æ)")
    )

    lines.append("5. Sumber bukti")
    lines.append("   biaya saat dicatat: event attempt_recorded di world.sqlite")
    lines.append("   status akhir, nominal dan id tagihan: ledger lokal (reservations, settlements, transitions)")
    if kind == "live":
        lines.append("   konfirmasi provider per ID: belum diverifikasi ke provider")
        lines.append("   total dapat dicocokkan manual dengan dashboard: tfc billing --live --invoice-usd NOMINAL")
    else:
        lines.append("   ledger fixture: biaya sintetis, tidak ada provider")
    return lines


def rate(part: int, whole: int) -> str:
    return f"{part}/{whole} = {100 * part / whole:.1f}%" if whole else f"{part}/0, {NONE}"


def tally(values) -> str:
    return ", ".join(f"{k} {v}" for k, v in sorted(Counter(values).items()))


def trouble(made: list[dict]) -> str:
    hit = [p for p in made if p["outcome"] in TROUBLE]
    reasons = f" (alasan: {tally(p['reason'] or '-' for p in hit)})" if hit else ""
    return f"{rate(len(hit), len(made))}{reasons}"


def blocks(events: list[tuple[dict, str]], items: list[dict], days: int) -> list[str]:
    made = [e for e, _ in events if e["kind"] == "decision_made"]
    closed = {e["day"] for e, _ in events if e["kind"] == "day_closed"}
    window = [e["payload"] for e in made if 1 <= e["day"] <= days]
    silent = sum(p["outcome"] not in ANSWERED and p["outcome"] != "budget_denied" for p in window)
    lines = [
        "Gangguan provider (deskriptif, terpisah dari rasio resmi)",
        f"   rate_limited, unavailable, unknown per kesempatan, hari 1..{days}: {trouble(window)}",
        f"   pembanding, tanpa jawaban dan bukan tertunda per kesempatan: {rate(silent, len(window))}. Angka resmi ada di evaluasi.py",
        "",
        "Statistik deskriptif per 24 hari dan per individu (keterangan, bukan syarat)",
    ]
    for start in range(1, days + 1, BLOCK):
        end = min(start + BLOCK - 1, days)
        span = [e for e in made if start <= e["day"] <= end]
        shut = len([d for d in closed if start <= d <= end])
        lines.append(f"hari {start}-{end}: hari ditutup {shut} dari {end - start + 1}")
        if not span:
            lines.append(f"   tidak ada kesempatan di blok ini, {NONE} (bukan nol)")
        else:
            lines.append(f"   gangguan provider: {trouble([e['payload'] for e in span])}")
        for agent in BEINGS:
            mine = [e["payload"] for e in span if e["payload"]["agent_id"] == agent]
            if not mine:
                lines.append(f"   {agent}  tidak ada kesempatan, {NONE} (bukan nol)")
                continue
            paid = [i for i in items if i["agent"] == agent and start <= i["day"] <= end and i["kind"] != "ganda_dunia"]
            history = sum(i["historical"] or 0 for i in paid)
            later = sum(final_of(i) for i in paid if i["kind"] == "susulan_dibayar")
            unknown = sum(i["historical"] is None and i["kind"] != "susulan_dibayar" and i["kind"] != "dibebaskan" for i in paid)
            cost = (
                f"biaya historis {history} Æ, susulan {later} Æ, belum diketahui {unknown}" if paid else "tidak ada permintaan berbiaya"
            )
            answered = [p for p in mine if p["outcome"] in ANSWERED]
            wrong = [p["reason"] or "-" for p in mine if p["outcome"] == "invalid"]
            valid = [p for p in mine if p["valid"]]
            lines.append(
                f"   {agent}  kesempatan {len(mine)} · hasil {tally(p['outcome'] for p in mine)} · {cost} · "
                f"tidak sah: {tally(wrong) or ('tidak ada' if answered else NONE)} · "
                f"tujuan berubah {sum(p['goal_changes'] for p in valid)} dari {len(valid)} keputusan sah · "
                f"catatan berubah {sum(bool(p['note_change']) for p in valid)} · "
                f"tindakan: {tally(p['action']['kind'] for p in valid) or ('tidak ada' if answered else NONE)}"
            )
    return lines


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("world", type=Path)
    parser.add_argument("ledger", type=Path)
    parser.add_argument("--days", type=int, default=72)
    args = parser.parse_args()
    try:
        manifest, events = load_world(args.world)
        kind, ledger = load_ledger(args.ledger)
    except (Unreadable, sqlite3.Error, TypeError, ValueError, KeyError) as error:
        print(f"lampiran tidak dibuat: {error}", file=sys.stderr)
        return 2
    run = manifest["run_id"]
    items, extra = classify(run, manifest["world_id"], events, ledger)
    label = "BIAYA NYATA" if kind == "live" else "biaya sintetis"
    print("LAMPIRAN, hanya keterangan. Tidak menentukan kelulusan. Hasil resmi tetap keluaran evaluasi.py.")
    print(f"dunia {args.world.name}, run {run}, ledger {kind} ({label}), hari dinilai 1..{args.days}")
    print()
    print("\n".join(costs(run, kind, items, extra, args.days)))
    print()
    print("\n".join(blocks(events, items, args.days)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
