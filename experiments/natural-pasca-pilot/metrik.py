"""Hitungan pengamat Natural. Fungsi murni atas baris dan event yang sudah dibaca analisis.py.

Tidak membuka berkas dan tidak mengubah masukan. Dari program dunia hanya tabel petanya yang dipakai.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from typing import Any, NamedTuple

from first_commit.worlds.natural_land import DRY, WATER, land_of
from first_commit.worlds.natural_types import CARRY_LIMIT, TOOL_DAYS

ANSWERED = ("ok", "invalid", "refused", "filtered")
ITEMS = ("water", "fiber")
PATHS = land_of("natural-9").paths
SHORT, LONG = 5, 24
PLAN_SOURCES = ("standing_plan", "continued_plan")
RECALL_DAYS = 3
ANSWER_DAYS, USE_DAYS, REPEAT_DAYS = 5, 10, 30
REPLY_DAYS = 3

MISSING = "data_hilang"
VERSION = "tidak_didukung_versi"
SOURCE = "tidak_ada_di_sumber"
EMPTY = "penyebut_kosong"
UNKNOWN = "nilai_belum_diketahui"
UNPROVEN = "bukti_biaya_hilang"

PLACE = re.compile(r"(?<![0-9a-z])l\d+(?![0-9a-z])", re.IGNORECASE)


class Ev(NamedTuple):
    ref: str
    order: int
    day: int
    kind: str
    p: dict[str, Any]
    cause: str | None


def absent(code: str, why: str) -> dict[str, Any]:
    return {"nilai": None, "kode": code, "alasan": why}


def ratio(part: int, whole: int) -> dict[str, Any]:
    found = {"pembilang": part, "penyebut": whole, "nilai": round(part / whole, 6) if whole else None}
    return found if whole else {**found, "kode": EMPTY}


def tally(values) -> dict[str, int]:
    return dict(sorted(Counter(values).items()))


def block_spans(first: int, last: int, size: int) -> list[tuple[int, int]]:
    """Blok mengikuti kalender dunia, mulai hari 1, supaya dua jendela yang berbeda tetap sebaris."""
    start = (first - 1) // size * size + 1
    return [(day, day + size - 1) for day in range(start, last + 1, size)]


def turns(rows: list[dict]) -> dict[str, Any]:
    chances = [r for r in rows if r["eligible"]]
    answered = [r for r in chances if r["outcome"] in ANSWERED]
    denied = [r for r in chances if r["outcome"] == "budget_denied"]
    silent = [r for r in chances if r["outcome"] not in ANSWERED and r["outcome"] != "budget_denied"]
    acts = [r for r in rows if r["act"]]
    measured = [r for r in chances if r["too_long"] is not None]
    if not chances:
        long_text = ratio(0, 0)
    elif len(measured) == len(chances):
        long_text = ratio(sum(r["too_long"] for r in chances), len(answered))
    else:
        long_text = chances[0]["too_long_gap"]
    known = all(r["triggers"] is not None for r in chances)
    return {
        "hari_individu": len(rows),
        "kesempatan": len(chances),
        "dijawab": ratio(len(answered), len(chances)),
        "sah": ratio(sum(r["valid"] for r in answered), len(answered)),
        "tidak_sah_per_alasan": tally(r["reason"] or "tanpa_alasan" for r in chances if r["outcome"] == "invalid"),
        "teks_terlalu_panjang": long_text,
        "tertunda": ratio(len(denied), len(chances)),
        "tertunda_per_penyebab": tally(r["reason"] or "tanpa_alasan" for r in denied),
        "tanpa_jawaban": ratio(len(silent), len(chances)),
        "tanpa_jawaban_per_hasil": tally(f"{r['outcome']}:{r['reason'] or '-'}" for r in silent),
        "tidur": sum(r["day_status"] == "resting" for r in rows),
        "tindakan_keputusan_baru": sum(r["source"] == "decision" for r in rows),
        "tindakan_otomatis": sum(r["source"] == "standing_plan" for r in rows),
        "langkah_dilanjutkan": sum(r["source"] == "continued_plan" for r in rows),
        "tanpa_tindakan": sum(r["act"] is None for r in rows),
        "kesempatan_tidak_sah_dengan_langkah_otomatis": sum(
            r["eligible"] and not r["valid"] and r["source"] == "standing_plan" for r in rows
        ),
        "hasil_tindakan": {
            name: tally(r["act"]["status"] for r in acts if r["source"] == name)
            for name in ("decision", *PLAN_SOURCES)
            if name != "continued_plan" or any(r["source"] == name for r in acts)
        },
        "tindakan": {
            kind: tally(r["act"]["status"] for r in acts if r["act"]["kind"] == kind)
            for kind in sorted({r["act"]["kind"] for r in acts})
        },
        "tidak_berhasil_per_sebab": tally(
            f"{r['act']['kind']}:{r['act']['status']}:{r['act']['reason']}" for r in acts if r["act"]["status"] != "done"
        ),
        "pemicu": tally(t for r in chances for t in r["triggers"])
        if known
        else absent(SOURCE, "turns_opened tidak ada, pemicu tidak direkonstruksi dari kronologi"),
    }


def costs(rows: list[dict]) -> dict[str, Any]:
    """Kiriman tanpa objek biaya dihitung sebagai bukti yang hilang, bukan sebagai kiriman gratis."""
    billed = [r["cost"] for r in rows if r["cost"]]
    lost = sum(r["bill"] == "hilang" for r in rows)
    chances = [r for r in rows if r["eligible"]]
    then = [c["then"] for c in billed]
    unknown, subtotal = then.count(None), sum(c for c in then if c is not None)
    sent = [r["sent"] for r in chances]

    def gap(unsure: int, missing: int) -> dict[str, Any]:
        why = [f"{missing} permintaan tidak punya bukti biaya"] if missing else []
        why += [f"{unsure} biaya belum diketahui"] if unsure else []
        return absent(UNPROVEN if missing else UNKNOWN, f"{' dan '.join(why)}. Bukan nol")

    def whole(amounts: list[int | None], missing: int) -> dict[str, Any] | int:
        known = [a for a in amounts if a is not None]
        if missing or len(known) < len(amounts):
            return {**gap(len(amounts) - len(known), missing), "subtotal_diketahui_ae": sum(known) if known else None}
        return sum(known)

    def per(count: int | None) -> dict[str, Any]:
        if count is None:
            return absent(SOURCE, "status pengiriman sebagian keputusan tidak ada di sumber")
        if unknown or lost:
            floor = round(subtotal / count, 2) if count else None
            return {**gap(unknown, lost), "pembilang_diketahui": subtotal, "penyebut": count, "batas_bawah": floor}
        return ratio(subtotal, count)

    final = [c["final"] for c in billed]
    if final and not lost and all(f is None for f in final):
        settled: dict[str, Any] | int = absent(SOURCE, "penyelesaian akhir hanya ada di ledger atau ekspor yang membawanya")
    else:
        settled = whole(final, lost)
    invalid = [r for r in chances if r["outcome"] == "invalid"]
    asked = [r for r in rows if r["cost"] or r["bill"] == "hilang"]
    names = ("input_tokens", "cached_input_tokens", "output_tokens")
    if any(r["tokens"] is None or None in [r["tokens"].get(name) for name in names] for r in asked):
        used = absent(SOURCE, "token per permintaan tidak ada untuk semua permintaan")
    else:
        used = {name: sum(r["tokens"][name] for r in asked) for name in names} if asked else {}
    sizes = [r["body_bytes"] for r in asked]
    return {
        "permintaan_berbiaya": len(billed),
        "permintaan_tanpa_bukti_biaya": lost,
        "kiriman_fixture_tanpa_biaya": sum(r["bill"] == "fixture_gratis" for r in rows),
        "diketahui_saat_kejadian_ae": subtotal,
        "belum_diketahui_saat_kejadian": unknown,
        "reservasi_ae": whole([c["reserved"] for c in billed], lost),
        "reservasi_masih_tertahan_saat_kejadian_ae": whole([c["reserved"] for c in billed if c["then"] is None], lost),
        "penyelesaian_akhir_ae": settled,
        "per_kesempatan": per(len(chances)),
        "per_keputusan_terkirim": per(None if None in sent else sum(sent)),
        "per_jawaban_sah": per(sum(r["valid"] for r in chances)),
        "biaya_jawaban_tidak_sah_ae": whole(
            [r["cost"]["then"] for r in invalid if r["cost"]], sum(r["bill"] == "hilang" for r in invalid)
        ),
        "token": used,
        "ukuran_permintaan_byte": ratio(sum(sizes), len(sizes))
        if None not in sizes
        else absent(SOURCE, "body_bytes tidak ada di sumber"),
    }


def people(rows: list[dict], messages: list[dict]) -> list[dict[str, Any]]:
    found = []
    for agent in sorted({r["agent"] for r in rows}):
        mine = sorted((r for r in rows if r["agent"] == agent), key=lambda r: r["day"])
        acts = [r["act"] for r in mine if r["act"]]
        places = [r["place"] for r in mine]
        ends = [r["energy_end"] for r in mine]
        seen = [r["energy_seen"] for r in mine if r["energy_seen"] is not None]
        found.append(
            {
                "individu": agent,
                "giliran": turns(mine),
                "lokasi_unik": len(set(places))
                if None not in places
                else absent(MISSING, "lokasi pagi sebagian hari tidak dapat ditentukan"),
                "perpindahan": ratio(sum(a["kind"] == "move" and a["status"] == "done" for a in acts), len(mine)),
                "tindakan_per_jenis": tally(a["kind"] for a in acts),
                "pesan_terkirim": sum(m["sender"] == agent for m in messages),
                "perubahan_tujuan": tally(op for r in mine for op in r["goal_ops"]),
                "perubahan_catatan": tally(op for r in mine for op in r["note_ops"]),
                "energi": {
                    "terlihat_pertama_ae": seen[0], "terlihat_terakhir_ae": seen[-1],
                    "akhir_hari_terakhir_ae": ends[-1] if ends[-1] is not None else absent(VERSION, "energi akhir hari hanya dicatat dunia tabungan"),
                }
                if seen
                else absent(SOURCE, "energi per hari tidak ada di sumber"),
                "biaya": costs(mine),
            }
        )
    return found


def fold_world(events: list[Ev], last: int, rules: str | None = None) -> dict[str, Any]:
    """Susun ulang stok dari event, lalu cocokkan dengan setiap pengamatan dan penutupan hari."""
    by_day: dict[int, list[Ev]] = defaultdict(list)
    for e in events:
        by_day[e.day].append(e)
    if gaps := sorted(set(range(1, last + 1)) - set(by_day)):
        return absent(MISSING, f"stok hanya dapat disusun dari hari 1 tanpa celah, hilang: {gaps}")
    first = {e.p["place_id"]: e.p for e in by_day[1] if e.kind == "observation_frozen"}
    carrying = {e.p["agent_id"]: dict(e.p["carrying"]) for e in by_day[1] if e.kind == "observation_frozen"}
    land = land_of(rules) if rules else None
    items, endless = land.things if land else ITEMS, bool(land and land.recipes)
    if len(first) < 5 or len(carrying) < 10:
        return absent(MISSING, "pengamatan hari 1 tidak memuat semua lokasi dan individu")
    capacity = {place: dict(p["capacity"]) for place, p in sorted(first.items())}
    stock = {place: dict(p["stock"]) for place, p in sorted(first.items())}
    if land:
        capacity, stock = ({place: dict(room) for place, room in land.capacity.items()} for _ in range(2))
    waiting = {place: dict.fromkeys(items, 0) for place in stock}
    for e in by_day[1] if land is None else ():
        if e.kind == "regrown":
            stock[e.p["place_id"]][e.p["item"]] -= e.p["qty"]
        elif e.kind == "decayed":
            stock[e.p["place_id"]][e.p["item"]] += e.p["qty"]

    def total(item: str) -> int:
        return sum(p[item] for pile in (stock, waiting, carrying) for p in pile.values())

    days, drops, issues = [], [], []
    for day in range(1, last + 1):
        flow = {i: {"awal": total(i), "tumbuh": 0, "lapuk": 0, "dipakai": 0, "dilepas": 0, "diambil": 0, "ditaruh": 0} for i in items}
        morning = None
        takes: dict[tuple[str, str], list[dict]] = defaultdict(list)
        used_room: Counter = Counter()

        def freeze() -> dict[str, dict[str, int]]:
            return {place: dict(pile) for place, pile in stock.items()}

        for e in by_day[day]:
            p = e.p
            if e.kind == "drop_released":
                waiting[p["place_id"]][p["item"]] -= p["qty"]
                stock[p["place_id"]][p["item"]] += p["qty"]
                flow[p["item"]]["dilepas"] += p["qty"]
            elif e.kind == "regrown":
                stock[p["place_id"]][p["item"]] += p["qty"]
                flow[p["item"]]["tumbuh"] += p["qty"]
            elif e.kind == "decayed":
                stock[p["place_id"]][p["item"]] -= p["qty"]
                flow[p["item"]]["lapuk"] += p["qty"]
            elif e.kind == "observation_frozen":
                morning = morning or freeze()
                if p["stock"] != stock[p["place_id"]] or p["carrying"] != carrying[p["agent_id"]]:
                    issues.append(f"hari {day}: pengamatan {e.ref} berbeda dari susunan stok")
            elif e.kind == "action_done":
                morning = morning or freeze()
                place, change, kind = p["from_place"], p["changes"], p["action"]["kind"]
                if kind in ("take", "drop") and p["action"]["item"] in items and endless:
                    item = p["action"]["item"]
                    if kind == "drop":
                        drops.append({
                            "ref": e.ref, "day": day, "agent": p["agent_id"], "place": place, "item": item, "status": p["status"],
                            "reason": p["reason"], "full_seen": False, "full_then": False, "room_before": None, "opened_by": None,
                        })
                    flow[item]["diambil" if kind == "take" else "ditaruh"] += abs((change.get("carrying") or {}).get(item, 0))
                elif kind in ("take", "drop") and p["action"]["item"] in items:
                    item = p["action"]["item"]
                    room = capacity[place][item] - stock[place][item] - waiting[place][item]
                    key = (place, item)
                    if kind == "drop":
                        open_at_dawn = capacity[place][item] - morning[place][item]
                        entry = {
                            "ref": e.ref, "day": day, "agent": p["agent_id"], "place": place, "item": item,
                            "status": p["status"], "reason": p["reason"], "full_seen": open_at_dawn <= 0, "full_then": room <= 0,
                            "room_before": room, "opened_by": None,
                        }
                        if p["status"] == "done":
                            used_room[key] += 1
                            if room <= 0:
                                issues.append(f"hari {day}: {e.ref} berhasil padahal susunan stok penuh")
                            elif used_room[key] > open_at_dawn:
                                entry["opened_by"] = next((t for t in takes[key] if not t["used"]), None)
                                if entry["opened_by"]:
                                    entry["opened_by"]["used"] = True
                                else:
                                    issues.append(f"hari {day}: {e.ref} tidak punya asal ruang")
                        elif p["reason"] == "lokasi_penuh" and room > 0:
                            issues.append(f"hari {day}: {e.ref} gagal karena penuh padahal susunan stok punya ruang")
                        drops.append(entry)
                    elif p["status"] == "done":
                        takes[key].append({"ref": e.ref, "agent": p["agent_id"], "room_before": room, "used": False})
                    if p["status"] == "done":
                        flow[item]["diambil" if kind == "take" else "ditaruh"] += 1
                for name, pile in (("carrying", carrying[p["agent_id"]]), ("stock", stock[place]), ("waiting", waiting[place])):
                    for item, qty in (change.get(name) or {}).items():
                        pile[item] += qty
                if (given := change.get("given")) and not change.get("tool"):
                    carrying[given["to"]][given["item"]] += 1
                for item, qty in (change.get("used") or {}).items():
                    flow[item]["dipakai"] += qty
            elif e.kind == "day_closed" and "flow" in p:
                for item, said in p["flow"].items():
                    mine = flow[item]
                    if (said["start"], said["regrown"], said["used"], said.get("decayed") or 0) != (
                        mine["awal"], mine["tumbuh"], mine["dipakai"], mine["lapuk"],
                    ):
                        issues.append(f"hari {day}: arus {item} berbeda dari day_closed")
        for item in items:
            f = flow[item]
            f["akhir"] = total(item)
            if f["awal"] + f["tumbuh"] - f["lapuk"] - f["dipakai"] != f["akhir"]:
                issues.append(f"hari {day}: jumlah {item} tidak seimbang")
        for place in stock:
            for item in items:
                if stock[place][item] < 0 or (not endless and stock[place][item] + waiting[place][item] > capacity[place][item]):
                    issues.append(f"hari {day}: stok {item} di {place} di luar kapasitas")
        days.append(
            {
                "hari": day,
                "arus": flow,
                "stok_pagi": morning or freeze(),
                "bawaan_akhir": {i: sum(c[i] for c in carrying.values()) for i in items},
                "menunggu_akhir": {i: sum(w[i] for w in waiting.values()) for i in items},
            }
        )
    return {"barang": list(items), "kapasitas": capacity, "hari": days, "penempatan": drops, "ketidaksesuaian": issues}


def ecology(rows: list[dict], world: dict[str, Any], span: tuple[int, int]) -> dict[str, Any]:
    acts = [r["act"] for r in rows if r["act"]]
    drops = [a for a in acts if a["kind"] == "drop"]
    done = [a for a in drops if a["status"] == "done"]
    crowded = [a for a in drops if a["reason"] == "lokasi_penuh"]
    found: dict[str, Any] = {
        "penempatan": ratio(len(done), len(drops)),
        "gagal_penuh_sejak_pengamatan": sum(a["status"] == "failed" for a in crowded),
        "gagal_penuh_baru_saat_eksekusi": sum(a["status"] == "conflict" for a in crowded),
        "gagal_tanpa_barang": sum(a["reason"] == "tidak_punya_barang" for a in drops),
        "pengambilan": ratio(
            sum(a["kind"] == "take" and a["status"] == "done" for a in acts), sum(a["kind"] == "take" for a in acts)
        ),
        "gagal_mengambil_per_sebab": tally(a["reason"] for a in acts if a["kind"] == "take" and a["status"] != "done"),
    }
    if "hari" not in world:
        return {**found, "stok_dan_arus": world, "berhasil_dengan_ruang_sejak_pagi": world, "berhasil_setelah_pengambilan": world}
    items = world["barang"]
    days = [d for d in world["hari"] if span[0] <= d["hari"] <= span[1]]
    mine = [d for d in world["penempatan"] if span[0] <= d["day"] <= span[1] and d["status"] == "done"]
    flows = {
        item: {name: sum(d["arus"][item][name] for d in days) for name in ("tumbuh", "lapuk", "dipakai", "dilepas", "diambil", "ditaruh")}
        | {"total_awal": days[0]["arus"][item]["awal"], "total_akhir": days[-1]["arus"][item]["akhir"]}
        for item in items
    } if days else {}
    slots = [(d["stok_pagi"][place][i], room[i]) for d in days for place, room in world["kapasitas"].items() for i in items if room[i]]
    whole_full = [all(d["stok_pagi"][p][i] >= room[i] for p, room in world["kapasitas"].items() for i in items) for d in days]
    return {
        **found,
        "berhasil_dengan_ruang_sejak_pagi": sum(d["opened_by"] is None for d in mine),
        "berhasil_setelah_pengambilan": sum(d["opened_by"] is not None for d in mine),
        "stok_dan_arus": {
            "arus": flows,
            "slot_penuh_pagi": ratio(sum(have >= room for have, room in slots), len(slots)),
            "slot_kosong_pagi": ratio(sum(have == 0 for have, _ in slots), len(slots)),
            "pagi_semua_lokasi_penuh": ratio(sum(whole_full), len(days)),
            "stok_pagi_hari_terakhir": days[-1]["stok_pagi"] if days else {},
            "bawaan_akhir": days[-1]["bawaan_akhir"] if days else {},
            "menunggu_akhir": days[-1]["menunggu_akhir"] if days else {},
        },
    }


def exploration(rows: list[dict], events: list[Ev] | None, span: tuple[int, int]) -> dict[str, Any]:
    """Lokasi dikunjungi dibaca dari lokasi pagi sejak hari 1, jadi bisa dibandingkan antar versi dunia."""
    visited: dict[str, dict[str, int]] = defaultdict(dict)
    moves = fresh = 0
    known = [r for r in rows if r["day"] <= span[1] and r["place"]]
    for r in sorted(known, key=lambda r: r["day"]):
        seen, act = visited[r["agent"]], r["act"]
        seen.setdefault(r["place"], r["day"])
        if act and act["kind"] == "move" and act["status"] == "done" and act["to"] != r["place"]:
            if span[0] <= r["day"]:
                moves += 1
                fresh += act["to"] not in seen
            seen.setdefault(act["to"], r["day"])
    found: dict[str, Any] = {
        "lokasi_per_individu": ratio(sum(map(len, visited.values())), len(visited)),
        "lokasi_dikunjungi_siapa_pun": len({place for seen in visited.values() for place in seen}),
        "pindah_ke_lokasi_baru": ratio(fresh, moves),
        "hari_terakhir_ada_lokasi_baru": max((day for seen in visited.values() for day in seen.values()), default=0),
    }
    if events is None:
        gap = absent(SOURCE, "hasil gabungan dan alat tidak ada di ekspor ringkas")
        return {**found, "gabungan": gap, "alat_dibuat": gap, "alat_dipakai": gap}
    acts = [e.p for e in events if e.kind == "action_done" and span[0] <= e.day <= span[1]]
    mixes = [p for p in acts if p["action"]["kind"] == "combine"]
    use: Counter = Counter()
    tools: dict[str, dict[str, Any]] = {}
    loads: dict[str, int] = {}
    for e in events:
        p = e.p
        if e.kind == "tool_worn":
            tools.pop(p["tool_id"], None)
        elif e.kind == "observation_frozen":
            loads[p["agent_id"]] = sum(p.get("carrying", {}).values()) + len(p.get("tools", []))
        elif e.kind == "action_done":
            change, who = p["changes"], p["agent_id"]
            mine = {t["kind"] for t in tools.values() if t["holder"] == who}
            kind, what = p["action"]["kind"], p["action"]
            if p["status"] == "done" and span[0] <= e.day <= span[1]:
                road = PATHS.get(p["from_place"], {}).get(what.get("to")) if kind == "move" else None
                use["raft"] += road == WATER and "raft" in mine
                use["jar"] += "jar" in mine and (road == DRY or what.get("steps") == 2)
                use["tool"] += kind == "take" and abs(sum((change.get("carrying") or {}).values())) == 2
                use["basket"] += kind == "take" and "basket" in mine and loads.get(who, 0) >= CARRY_LIMIT
            if tool := change.get("tool"):
                tools[tool["tool_id"]] = tool
    return {
        **found,
        "gabungan": {
            "dicoba": len(mixes),
            "berhasil": sum(p["status"] == "done" for p in mixes),
            "tanpa_hasil": sum(p["reason"] == "tidak_menghasilkan" for p in mixes),
            "bahan_kurang": sum(p["reason"] == "tidak_punya_barang" for p in mixes),
        },
        "alat_dibuat": tally(p["changes"]["tool"]["kind"] for p in mixes if p["status"] == "done"),
        "alat_dipakai": {kind: qty for kind, qty in sorted(use.items()) if qty},
    }


def sharing(events: list[Ev] | None, span: tuple[int, int]) -> dict[str, Any]:
    """Pemberian dan permintaan langsung. Dipenuhi berarti yang diminta memberi barang itu kepada peminta sesudah harinya."""
    names = ("memberi", "gagal_per_sebab", "barang", "meminta", "dipenuhi", "pasangan", "pemberi", "bahan_dipakai_menggabung")
    if events is None:
        return dict.fromkeys(names, absent(SOURCE, "pemberian dan permintaan tidak ada di ekspor ringkas"))
    acts = [(e.day, e.p) for e in events if e.kind == "action_done" and span[0] <= e.day <= span[1]]
    tries = [(day, p) for day, p in acts if p["action"]["kind"] == "give"]
    gifts = [(day, p["agent_id"], p["changes"]["given"]["to"], p["changes"]["given"]["item"], bool(p["changes"].get("tool"))) for day, p in tries if p["status"] == "done"]
    asks = [(e.day, e.p) for e in events if e.kind == "goods_asked" and span[0] <= e.day <= span[1]]
    kept = sum(
        any(giver == p["recipient"] and to == p["sender"] and item == p["item"] and day < when <= day + ANSWER_DAYS for when, giver, to, item, _ in gifts)
        for day, p in asks
    )
    mixes = [(day, p["agent_id"], p["changes"]["used"]) for day, p in acts if p["action"]["kind"] == "combine" and p["status"] == "done"]
    goods = [g for g in gifts if not g[4]]
    helped = sum(any(who == to and item in used and day < when <= day + USE_DAYS for when, who, used in mixes) for day, _, to, item, _ in goods)
    ways = {(giver, to) for _, giver, to, _, _ in gifts}
    return {
        "memberi": ratio(len(gifts), len(tries)),
        "gagal_per_sebab": tally(p["reason"] for _, p in tries if p["status"] != "done"),
        "barang": tally(item for _, _, _, item, _ in gifts),
        "meminta": len(asks),
        "dipenuhi": ratio(kept, len(asks)),
        "pasangan": {"semua": len({frozenset(way) for way in ways}), "dua_arah": sum(a < b and (b, a) in ways for a, b in ways)},
        "pemberi": tally(giver for _, giver, _, _, _ in gifts),
        "bahan_dipakai_menggabung": ratio(helped, len(goods)),
    }


def building(events: list[Ev] | None, span: tuple[int, int]) -> dict[str, Any]:
    """Bangunan bersama. Pemakaian kebun tidak bisa ditunjuk ke satu individu, jadi hanya bengkel dan jembatan yang dihitung."""
    names = ("memasang", "gagal_per_sebab", "per_bangunan", "pemasang", "terpanjang_sendirian", "lapuk", "jadi", "selesai", "pemakaian", "menyusul_5_hari")
    if events is None:
        return dict.fromkeys(names, absent(SOURCE, "bangunan tidak ada di ekspor ringkas"))
    inside = [e for e in events if span[0] <= e.day <= span[1]]
    tries = [(e.day, e.p) for e in inside if e.kind == "action_done" and e.p["action"]["kind"] == "build"]
    placed = [(day, p["agent_id"], p["from_place"]) for day, p in tries if p["status"] == "done"]
    done = [{"hari": e.day, "jenis": e.p["kind"], "lokasi": e.p["place_id"], "pemasang": e.p["placed_by"]} for e in inside if e.kind == "site_done"]
    use: Counter = Counter()
    helped: dict[str, set[str]] = defaultdict(set)
    bridge, rafts = False, {}
    for e in events:
        p = e.p
        if e.kind == "site_done":
            helped[p["place_id"]] = set(p["placed_by"])
            bridge |= p["kind"] == "bridge"
        elif e.kind == "site_gone":
            bridge &= p["kind"] != "bridge"
        elif e.kind == "tool_worn":
            rafts.pop(p["tool_id"], None)
        elif e.kind == "action_done":
            tool, who = p["changes"].get("tool"), p["agent_id"]
            used = None
            if p["status"] == "done" and span[0] <= e.day <= span[1]:
                if p["action"]["kind"] == "combine" and tool and tool["last_day"] - tool["made_day"] > TOOL_DAYS:
                    used = "workshop", p["from_place"]
                elif bridge and p["action"]["kind"] == "move" and {p["from_place"], p["action"].get("to")} == {"gimo", "osta"} and who not in rafts.values():
                    used = "bridge", "gimo"
            if used:
                use[f"{used[0]} {'pemasang' if who in helped[used[1]] else 'bukan pemasang'}"] += 1
            if tool and tool["kind"] == "raft":
                rafts[tool["tool_id"]] = tool["holder"]
    first = {place: min(day for day, _, at in placed if at == place) for place in {at for _, _, at in placed}}
    followed = sum(any(at == place and who != starter and begin < day <= begin + ANSWER_DAYS for day, who, at in placed)
                   for place, begin in first.items() for starter in [next(w for d, w, at in placed if d == begin and at == place)])
    return {
        "memasang": ratio(len(placed), len(tries)),
        "gagal_per_sebab": tally(p["reason"] for _, p in tries if p["status"] != "done"),
        "per_bangunan": tally(at for _, _, at in placed),
        "pemasang": tally(who for _, who, _ in placed),
        "terpanjang_sendirian": max((max(Counter(w for _, w, at in placed if at == place).values()) for place in first), default=0),
        "lapuk": sum(e.kind == "site_worn" for e in inside),
        "jadi": tally(d["jenis"] for d in done),
        "selesai": done,
        "pemakaian": dict(sorted(use.items())),
        "menyusul_5_hari": ratio(followed, len(first)),
    }


def personal_files(events: list[Ev] | None, span: tuple[int, int]) -> dict[str, Any]:
    """Berkas pribadi sejak natural-12, termasuk kotak dan panduannya sejak natural-18. Isi dan nama kotak tidak ditulis ke hasil."""
    names = ("perubahan", "ditolak_per_sebab", "pengguna", "pencarian_tanpa_hasil", "merapikan", "dihapus", "ukuran_aku", "umur_baris_aku_tertua", "kotak", "panduan_tampil", "penulis_panduan")
    if events is None:
        return dict.fromkeys(names, absent(SOURCE, "berkas pribadi tidak ada di ekspor ringkas"))
    inside = [e for e in events if span[0] <= e.day <= span[1]]
    done = [e.p for e in inside if e.kind == "file_changed"]
    views = [(e.day, e.p) for e in inside if e.kind == "observation_frozen" and e.p.get("desk")]
    searches, empty, waiting = sum(p["op"] == "find" for p in done), 0, {}
    for e in inside:
        if e.kind == "file_changed" and e.p["op"] == "find":
            waiting[e.p["agent_id"]] = e.day
        elif e.kind == "observation_frozen" and e.p.get("desk") and waiting.get(e.p["agent_id"], e.day) < e.day:
            looked = e.p["desk"]["opened"]
            empty += bool(looked and looked["kind"] == "find" and not looked["notes"])
            del waiting[e.p["agent_id"]]
    last = {p["agent_id"]: (day, p["desk"]) for day, p in views}
    answered = {(e.p["agent_id"], e.day) for e in inside if e.kind == "decision_made" and e.p["valid"]}
    chances = {(p["agent_id"], day) for day, p in views if p["desk"].get("whole") is not None} & answered
    cuts = {(e.p["agent_id"], e.day) for e in inside if e.kind == "file_changed" and e.p["op"] in ("remove", "merge")}
    dropped = sum(len(p["numbers"]) if "numbers" in p else 1 for p in done if p["op"] in ("remove", "merge"))
    released = sum(len(p.get("dropped", [])) for p in done)
    old_notes = sum(e.kind == "note_changed" and e.p["op"] == "retract" for e in inside)
    return {
        "perubahan": tally(p["op"] for p in done),
        "ditolak_per_sebab": tally(e.p["reason"] for e in inside if e.kind == "file_refused"),
        "pengguna": {op: len({p["agent_id"] for p in done if p["op"] == op}) for op in sorted({p["op"] for p in done})},
        "pencarian_tanpa_hasil": ratio(empty, searches - len(waiting)),
        "merapikan": ratio(len(chances & cuts), len(chances)),
        "dihapus": {"baris": dropped, "catatan_lama": old_notes, "dilepas_kotak": released},
        "ukuran_aku": {who: desk["used"] for who, (_, desk) in sorted(last.items())},
        "umur_baris_aku_tertua": {who: day - min(line["day"] for line in desk["lines"]) for who, (day, desk) in sorted(last.items()) if desk["lines"]},
        "kotak": {who: len(desk["boxes"]) for who, (_, desk) in sorted(last.items()) if desk.get("boxes")},
        "panduan_tampil": ratio(sum("guide" in p["desk"] for _, p in views), sum("guide_used" in p["desk"] for _, p in views)),
        "penulis_panduan": len({p["agent_id"] for p in done if p["op"] == "guide"}),
    }


def speech(events: list[Ev] | None, span: tuple[int, int]) -> dict[str, Any]:
    """Pesan bersama tindakan sejak natural-17, dan pesan dari cara mana pun yang disusul pesan balik."""
    if events is None:
        return dict.fromkeys(("terkirim", "gagal_per_sebab", "disusul_balik"), absent(SOURCE, "usaha mengirim tidak ada di ekspor ringkas"))
    tried = [e.p["said"] for e in events if e.kind == "message_tried" and span[0] <= e.day <= span[1]]
    sent = [(e.day, e.p["sender"], e.p["recipient"]) for e in events if e.kind == "message_sent" and span[0] <= e.day <= span[1]]
    back = sum(any(a == to and b == who and day < when <= day + REPLY_DAYS for when, a, b in sent) for day, who, to in sent)
    return {
        "terkirim": ratio(sum(s["status"] == "done" for s in tried), len(tried)),
        "gagal_per_sebab": tally(s["reason"] for s in tried if s["status"] != "done"),
        "disusul_balik": ratio(back, len(sent)),
    }


def repeated_failures(events: list[Ev] | None, span: tuple[int, int]) -> dict[str, Any]:
    """Kegagalan yang tindakan, barang dan sebabnya sama dengan kegagalan individu itu dalam REPEAT_DAYS hari sebelumnya."""
    if events is None:
        return {"berulang": absent(SOURCE, "tindakan lengkap tidak ada di ekspor ringkas"), "berulang_per_sebab": absent(SOURCE, "tindakan lengkap tidak ada di ekspor ringkas")}
    last: dict[tuple, int] = {}
    failed, again = 0, []
    for e in events:
        if e.kind != "action_done" or e.p["status"] == "done" or e.day > span[1]:
            continue
        act = e.p["action"]
        what = act.get("item") or "+".join(sorted(act.get("items") or [])) or act.get("to")
        key = e.p["agent_id"], act["kind"], what, e.p["reason"]
        if e.day >= span[0]:
            failed += 1
            if key in last and e.day - last[key] <= REPEAT_DAYS:
                again.append(e.p["reason"])
        last[key] = e.day
    return {"berulang": ratio(len(again), failed), "berulang_per_sebab": tally(again)}


def meetings(rows: list[dict]) -> dict[tuple[str, str], set[int]] | None:
    """Pasangan yang berada di lokasi sama pada pengamatan pagi, menurut paling sedikit satu yang bangun."""
    if any(r["present"] is None and r["day_status"] != "resting" for r in rows):
        return None
    found: dict[tuple[str, str], set[int]] = defaultdict(set)
    for r in rows:
        for other in r["present"] or []:
            found[tuple(sorted((r["agent"], other)))].add(r["day"])
    return found


def pair_of(message: dict) -> tuple[str, str] | None:
    return tuple(sorted((message["sender"], message["recipient"]))) if message["recipient"] else None


def arrivals(messages: list[dict], everything: list[dict]) -> dict[str, Any]:
    """Nasib pesan menurut data yang diberikan. Batas waktunya ditentukan pemanggil."""
    contexts_known = all(m["context_known"] for m in messages)
    basis = "context_day" if contexts_known else "available_day"
    answered = same = 0
    for m in messages:
        if m["recipient"] and m[basis]:
            back = [o["day"] for o in everything if (o["sender"], o["recipient"]) == (m["recipient"], m["sender"]) and o["day"] >= m[basis]]
            answered += bool(back)
            same += m[basis] in back
    return {
        "tersedia_bagi_penerima": ratio(sum(m["available_day"] is not None for m in messages), len(messages)),
        "masuk_konteks": ratio(sum(m["context_day"] is not None for m in messages), len(messages))
        if contexts_known
        else absent(SOURCE, "items_loaded tidak ada, ketersediaan bukan bukti pesan masuk permintaan"),
        "diikuti_pesan_balik": {
            **ratio(answered, len(messages)),
            "dasar": "sesudah masuk konteks" if contexts_known else "sesudah tersedia",
            "pada_hari_yang_sama": same,
        },
        "pesan_dengan_penerima_tidak_diketahui": sum(m["recipient"] is None for m in messages),
    }


def communication(rows: list[dict], messages: list[dict], everything: list[dict], until: int) -> dict[str, Any]:
    tried = [r["act"] for r in rows if r["act"] and r["act"]["kind"] == "say"]
    met = meetings(rows)
    pairs = {pair_of(m) for m in messages} - {None}
    ways = {(m["sender"], m["recipient"]) for m in messages if m["recipient"]}
    return {
        "diamati_sampai_hari": until,
        "usaha_kirim": len(tried),
        "terkirim": ratio(sum(a["status"] == "done" for a in tried), len(tried)),
        "gagal_per_sebab": tally(a["reason"] for a in tried if a["status"] != "done"),
        **arrivals(messages, everything),
        "balasan_terbukti": absent(SOURCE, "dunia tidak merekam tautan balasan"),
        "pasangan_unik": len(pairs),
        "pasangan_dua_arah": sum((a, b) in ways and (b, a) in ways for a, b in pairs),
        "hari_bersama": {
            "pasangan_pernah_bertemu": len(met),
            "pasangan_hari": ratio(sum(map(len, met.values())), 45 * len({r["day"] for r in rows})),
            "pasangan_bertemu_tanpa_pesan": len(set(met) - pairs),
        }
        if met is not None
        else absent(SOURCE, "daftar yang hadir tidak ada"),
    }


def components(messages: list[dict], agents: list[str]) -> list[list[str]]:
    parent = {a: a for a in agents}

    def root(a: str) -> str:
        while parent[a] != a:
            a = parent[a]
        return a

    for m in messages:
        if m["recipient"]:
            low, high = sorted((root(m["sender"]), root(m["recipient"])))
            parent[high] = low
    groups: dict[str, list[str]] = defaultdict(list)
    for a in agents:
        groups[root(a)].append(a)
    return sorted((sorted(g) for g in groups.values()), key=lambda g: (-len(g), g))


def between(items: list[dict], first: int, last: int) -> list[dict]:
    return [i for i in items if first <= i["day"] <= last]


def network(snapshot: tuple[list[dict], list[dict]], whole: tuple[list[dict], list[dict]], span: tuple[int, int], frozen: int) -> dict[str, Any]:
    """snapshot memuat baris dan pesan sebagaimana diketahui pada hari pembekuan, whole sampai akhir jendela."""
    rows, early = (between(part, span[0], frozen) for part in snapshot)
    agents = sorted({r["agent"] for r in rows})
    groups = components(early, agents)
    side = {a: i for i, g in enumerate(groups) for a in g}
    met = meetings(rows)
    edges = []
    for pair in sorted({pair_of(m) for m in early} - {None}):
        mine = [m for m in early if pair_of(m) == pair]
        edges.append(
            {
                "pasangan": list(pair),
                "pesan": {f"{a}->{b}": sum((m["sender"], m["recipient"]) == (a, b) for m in mine) for a, b in (pair, pair[::-1])},
                "hari_bersama": len(met.get(pair, ())) if met is not None else None,
            }
        )
    alone, unsure = {g[0] for g in groups if len(g) == 1}, {m["sender"] for m in early if not m["recipient"]}
    known = sum(m["recipient"] is not None for m in early)
    result: dict[str, Any] = {
        "rentang": [span[0], frozen],
        "kelompok_dibekukan_pada_hari": frozen,
        "pesan_dengan_penerima_diketahui": ratio(known, len(early)),
        "komponen": [g for g in groups if len(g) > 1],
        "tanpa_pesan": sorted(alone - unsure),
        "hanya_pesan_tanpa_penerima_diketahui": sorted(alone & unsure),
        "hubungan": edges,
    }
    if frozen >= span[1]:
        result["sesudah_beku"] = absent(MISSING, "jendela berakhir pada hari pembekuan, tidak ada data sesudahnya yang dibaca")
        return result
    late_rows, late = (between(part, frozen + 1, span[1]) for part in whole)
    told = [m for m in late if m["recipient"]]
    crossing = [m for m in told if side.get(m["sender"], m["sender"]) != side.get(m["recipient"], m["recipient"])]
    met = meetings(late_rows)
    result["sesudah_beku"] = {
        "hari": [frozen + 1, span[1]],
        "pesan": len(late),
        "pesan_dengan_penerima_tidak_diketahui": len(late) - len(told),
        "pesan_lama_yang_penerimanya_baru_diketahui": sum(m["recipient"] is not None for m in between(whole[1], span[0], frozen)) - known,
        "pesan_lintas_kelompok": ratio(len(crossing), len(told)),
        "pertama_lintas_kelompok": {"hari": crossing[0]["day"], "pesan": crossing[0]["id"], "event": crossing[0]["ref"]} if crossing else None,
        "pasangan_hari_bersama": None
        if met is None
        else {
            "dalam_kelompok": sum(len(d) for (a, b), d in met.items() if side.get(a, a) == side.get(b, b)),
            "lintas_kelompok": sum(len(d) for (a, b), d in met.items() if side.get(a, a) != side.get(b, b)),
        },
    }
    return result


def _choice(plan: dict[str, Any], row: dict[str, Any], day: int) -> str:
    if not row["valid"]:
        return "tidak ada pilihan sah"
    if row["source"] == "continued_plan":
        return "dilanjutkan"
    shut = plan["penutupan"]
    if shut and shut["hari"] == day and shut["alasan"] in ("replaced", "cancelled"):
        return "dibatalkan" if shut["alasan"] == "cancelled" else "diganti"
    return "ditunda"


def plan_list(events: list[Ev], rows: list[dict], span: tuple[int, int]) -> list[dict[str, Any]]:
    at = {(r["agent"], r["day"]): r for r in rows}
    found: dict[str, dict[str, Any]] = {}
    for e in events:
        p = e.p
        if e.kind == "plan_set":
            plan = p["plan"]
            found[plan["plan_id"]] = {
                "plan_id": plan["plan_id"], "individu": p["agent_id"], "dibuka_hari": e.day, "event_pembukaan": e.ref,
                "keputusan_asal": plan["decision_id"], "jumlah_langkah": len(plan["steps"]),
                "jenis_langkah": [s["kind"] for s in plan["steps"]], "hari_langkah": [plan["start_day"], plan["end_day"]],
                "tinjauan_dipilih": {"kejadian": plan["review_on"], "hari": plan["review_day"], "sesudah_langkah": plan.get("review_after")},
                "langkah": [], "posisi_terakhir": 0, "penundaan": [], "pilihan": [], "kesempatan_saat_aktif": [], "penutupan": None,
            }
        elif e.kind == "action_done" and p["plan_id"]:
            plan = found[p["plan_id"]]
            plan["langkah"].append({"hari": e.day, "langkah": p["step"], "jenis": p["action"]["kind"], "status": p["status"], "alasan": p["reason"], "event": e.ref})
            plan["posisi_terakhir"] = p["step"] + 1
        elif e.kind == "plan_postponed":
            found[p["plan_id"]]["penundaan"].append({"hari": e.day, "sebab": p["cause"], "lama": p["days"], "event": e.ref})
        elif e.kind == "plan_closed":
            plan, row = found[p["plan_id"]], at.get((p["agent_id"], e.day))
            by_choice = p["reason"] in ("replaced", "cancelled")
            chosen = row["act"] if by_choice and row and row["source"] == "decision" else None
            plan["penutupan"] = {
                "hari": e.day, "alasan": p["reason"], "event": e.ref, "event_penyebab": e.cause,
                "keputusan": p["decision_id"],
                "pemicu_keputusan": (row["triggers"] if row and row["triggers"] is not None else absent(SOURCE, "turns_opened tidak ada")) if by_choice else [],
                "tindakan_pengganti": chosen and {"jenis": chosen["kind"], "status": chosen["status"], "event": chosen["ref"]},
            }
    for plan in found.values():
        end = plan["penutupan"]["hari"] if plan["penutupan"] else span[1]
        for day in range(plan["dibuka_hari"] + 1, end + 1):
            row = at.get((plan["individu"], day))
            if row and row["eligible"]:
                plan["kesempatan_saat_aktif"].append(
                    {"hari": day, "pemicu": row["triggers"], "hasil": row["outcome"], "sah": row["valid"], "sumber_tindakan": row["source"]}
                )
                plan["pilihan"].append({"hari": day, "pilihan": _choice(plan, row, day)}
                )
        plan["status_di_batas"] = plan["penutupan"]["alasan"] if plan["penutupan"] else "masih_aktif"
        plan["dibuka_sebelum_jendela"] = plan["dibuka_hari"] < span[0]
    return [p for p in found.values() if p["penutupan"] is None or p["penutupan"]["hari"] >= span[0]]


def plan_totals(plans: list[dict] | None, rows: list[dict], span: tuple[int, int], gap: dict[str, Any] | None) -> dict[str, Any]:
    steps = [r["act"] for r in rows if r["source"] in PLAN_SOURCES]
    found: dict[str, Any] = {
        "dibuka": sum(bool(r["act"]) and r["act"]["kind"] == "set_plan" and r["act"]["status"] == "done" for r in rows),
        "langkah_berhasil": ratio(sum(a["status"] == "done" for a in steps), len(steps)),
    }
    if plans is None:
        return {**found, "pilihan_saat_ditanya": gap, "hari_tertunda": gap, "ditutup_per_alasan": gap, "masih_aktif_di_batas": gap, "tindakan_pengganti": gap, "pemicu_penutupan": gap}
    shut = [p["penutupan"] for p in plans if p["penutupan"] and span[0] <= p["penutupan"]["hari"] <= span[1]]
    chosen = [c for c in shut if c["alasan"] in ("replaced", "cancelled")]
    known = all(isinstance(c["pemicu_keputusan"], list) for c in chosen)
    return {
        **found,
        "pilihan_saat_ditanya": tally(c["pilihan"] for p in plans for c in p["pilihan"] if span[0] <= c["hari"] <= span[1]),
        "hari_tertunda": sum(d["lama"] for p in plans for d in p["penundaan"] if span[0] <= d["hari"] <= span[1]),
        "ditutup_per_alasan": tally(c["alasan"] for c in shut),
        "masih_aktif_di_batas": sum(
            p["dibuka_hari"] <= span[1] and (p["penutupan"] is None or p["penutupan"]["hari"] > span[1]) for p in plans
        ),
        "tindakan_pengganti": tally(c["tindakan_pengganti"]["jenis"] for c in chosen if c["tindakan_pengganti"]),
        "pemicu_penutupan": tally(t for c in chosen for t in c["pemicu_keputusan"])
        if known
        else absent(SOURCE, "turns_opened tidak ada, pemicu tidak direkonstruksi dari kronologi"),
    }


def summary(rows, messages, plans, plan_gap, world, span, present_days, events=None) -> dict[str, Any]:
    """Semua masukan harus sudah dipotong pada span[1], supaya hari sesudahnya tidak ikut."""
    inside = [r for r in rows if span[0] <= r["day"] <= span[1]]
    mail = [m for m in messages if span[0] <= m["day"] <= span[1]]
    wanted = list(range(span[0], span[1] + 1))
    have = [d for d in wanted if d in present_days]
    return {
        "hari": list(span),
        "hari_tersedia": ratio(len(have), len(wanted)),
        "lengkap": have == wanted,
        "giliran": turns(inside),
        "rencana": plan_totals(plans, inside, span, plan_gap),
        "ekologi": ecology(inside, world, span),
        "penjelajahan": exploration(rows, events, span),
        "berbagi": sharing(events, span),
        "bangunan": building(events, span),
        "berkas": personal_files(events, span),
        "kegagalan": repeated_failures(events, span),
        "bicara": speech(events, span),
        "komunikasi": communication(inside, mail, messages, span[1]),
        "biaya": costs(inside),
        "individu": people(inside, mail),
    }


def candidate(kind: str, name: str, days: list[int], agents: list[str], refs: list[str], proof: dict, limit: str, other: list[str]) -> dict:
    return {
        "id": f"{kind}/{name}", "jenis": kind, "hari_awal": min(days), "hari_akhir": max(days), "individu": sorted(set(agents)),
        "event_sumber": refs, "bukti": proof, "batas_bukti": limit, "penjelasan_alternatif": other, "status_tinjauan": "belum_ditinjau",
    }


def broken_plans(plans: list[dict]) -> list[dict]:
    found = []
    for p in plans:
        shut = p["penutupan"]
        if not shut or shut["alasan"] not in ("replaced", "cancelled"):
            continue
        chosen = shut["tindakan_pengganti"]
        found.append(
            candidate(
                "rencana_terputus", p["plan_id"], [p["dibuka_hari"], shut["hari"]], [p["individu"]],
                [p["event_pembukaan"], *(s["event"] for s in p["langkah"]), shut["event"], *([chosen["event"]] if chosen else [])],
                {
                    "alasan_penutupan": shut["alasan"], "langkah_dicoba": p["posisi_terakhir"], "jumlah_langkah": p["jumlah_langkah"],
                    "pemicu_keputusan": shut["pemicu_keputusan"], "tindakan_pengganti": chosen,
                },
                "Sebelum natural-6, setiap keputusan baru yang sah menutup rencana, apa pun maksudnya. Event tidak merekam apakah individu ingin mengakhirinya.",
                [
                    "individu memang memilih mengganti niatnya",
                    "individu mengira rencana tetap berjalan sesudah satu tindakan selingan",
                    "pilihan model berbeda pada permintaan yang sama",
                ],
            )
        )
    return found


def opened_rooms(world: dict[str, Any], rows: list[dict], messages: list[dict], span: tuple[int, int]) -> list[dict]:
    pairs = []
    if "hari" in world:
        for d in world["penempatan"]:
            if d["opened_by"] and span[0] <= d["day"] <= span[1]:
                proof = {"kapasitas": "terverifikasi", "ruang_sebelum_pengambilan": d["opened_by"]["room_before"], "ruang_sebelum_penempatan": d["room_before"]}
                pairs.append((d["day"], d["place"], d["item"], d["opened_by"]["agent"], d["opened_by"]["ref"], d["agent"], d["ref"], proof))
    else:
        queues: dict[tuple, list[dict]] = defaultdict(list)
        inside = [r for r in rows if span[0] <= r["day"] <= span[1] and r["act"] and r["act"]["status"] == "done"]
        for r in sorted(inside, key=lambda r: (r["day"], r["act"]["order"])):
            a = r["act"]
            key = (r["day"], a["from"], a["item"])
            if a["kind"] == "take":
                queues[key].append(r)
            elif a["kind"] == "drop" and queues[key]:
                t = queues[key].pop(0)
                proof = {"kapasitas": absent(SOURCE, "stok pagi tidak ada di ekspor ringkas, bisa jadi ruang sudah ada sebelumnya")}
                pairs.append((*key, t["agent"], t["act"]["ref"], r["agent"], a["ref"], proof))
    found = []
    for day, place, item, taker, take_ref, dropper, drop_ref, proof in pairs:
        talk = [
            m["id"] for m in messages
            if m["day"] < day and m["recipient"] and m["recipient_day"] <= day and pair_of(m) == tuple(sorted((taker, dropper)))
        ]
        found.append(
            candidate(
                "ruang_dibuka_individu_lain", f"d{day:03d}-{place}-{item}-{dropper}", [day], [taker, dropper], [take_ref, drop_ref],
                {**proof, "lokasi": place, "barang": item, "pengambil": taker, "penaruh": dropper, "pesan_sebelumnya_antar_keduanya": {"rentang": [1, day - 1], "id": talk}},
                "Kecocokan waktu dan kapasitas saja. Urutan tindakan diundi, jadi ini bukan bukti koordinasi yang disepakati.",
                ["urutan undian kebetulan menguntungkan", "keduanya bertindak sendiri-sendiri", "ada kesepakatan lewat pesan, perlu dibaca manual"],
            )
        )
    return found


def social_candidates(net: dict[str, Any], early: list[dict], whole: list[dict]) -> list[dict]:
    limit = "Kelompok dihitung sesudah melihat data dan belum membuktikan preferensi sosial. Peluang bertemu tidak merata."
    other = ["berbagi lokasi awal", "jarang berpindah", "satu pesan cukup untuk menyambung dua kelompok"]
    found, frozen = [], net["kelompok_dibekukan_pada_hari"]
    for group in net["komponen"]:
        mine = [m for m in between(early, *net["rentang"]) if m["sender"] in group and m["recipient"]]
        edges = [h for h in net["hubungan"] if h["pasangan"][0] in group]
        found.append(
            candidate(
                "kelompok_pesan", "-".join(group), [m["day"] for m in mine], group, [m["ref"] for m in mine],
                {"rentang": net["rentang"], "pesan": len(mine), "hubungan": edges}, limit, other,
            )
        )
    first = net["sesudah_beku"].get("pertama_lintas_kelompok")
    if first:
        m = next(m for m in whole if m["id"] == first["pesan"])
        found.append(
            candidate(
                "pesan_lintas_kelompok", m["id"], [m["day"]], [m["sender"], m["recipient"]], [m["ref"]],
                {"kelompok_dibekukan_pada_hari": frozen}, limit, other,
            )
        )
    return found


def text_candidates(texts: list[dict], rows: list[dict], messages: list[dict], places: set[str], span: tuple[int, int]) -> list[dict]:
    """Hanya ID, token lokasi dan hari yang keluar. Isi teks tidak pernah disalin. Teks di luar jendela tidak dibaca."""
    named = [(t, {p.lower() for p in PLACE.findall(t["text"])}) for t in between(texts, *span)]
    arrived = {m["id"]: m for m in messages}
    limit = "Pencocokan token lokasi, bukan pemahaman isi. Kalimat bisa berupa pertanyaan, sangkalan atau kutipan."
    found = []
    strange: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for t, tokens in named:
        for token in tokens - places:
            strange[t["author"], token].append(t)
    for (author, token), mine in sorted(strange.items()):
        carriers = [
            t for t, tokens in named
            if token in tokens and t["message_id"] and arrived[t["message_id"]]["recipient"] == author
            and (arrived[t["message_id"]]["available_day"] or 10**9) <= mine[0]["day"]
        ]
        found.append(
            candidate(
                "lokasi_tidak_dikenal_dalam_teks", f"{author}-{token}", [t["day"] for t in mine], [author, *(t["author"] for t in carriers)],
                [*(t["ref"] for t in carriers), *(t["ref"] for t in mine)],
                {"token": token, "penyebutan": len(mine), "pesan_diterima_lebih_dulu": [t["message_id"] for t in carriers]},
                limit, ["kesalahan independen", "salah hitung cincin lokasi", "menyalin dari pesan yang diterima"],
            )
        )
    for r in rows:
        act = r["act"]
        if not (span[0] <= r["day"] <= span[1] and act and act["kind"] == "move" and act["status"] == "done"):
            continue
        recent = range(r["day"] - RECALL_DAYS, r["day"] + 1)
        heard, own = [], []
        for t, tokens in named:
            m = arrived.get(t["message_id"])
            if m and m["recipient"] == r["agent"] and m["available_day"] in recent:
                if act["to"] in tokens or (tokens and m["available_day"] == r["day"]):
                    heard.append((t, act["to"] in tokens))
            elif not t["message_id"] and t["author"] == r["agent"] and t["day"] in recent and act["to"] in tokens:
                own.append(t)
        before = [o["day"] for o in rows if o["agent"] == r["agent"] and o["day"] < r["day"] and o["place"] == act["to"]]
        name, days = f"{r['agent']}-d{r['day']:03d}", [r["day"]]
        if heard:
            found.append(
                candidate(
                    "pindah_sesudah_pesan_menyebut_lokasi", name, days + [t["day"] for t, _ in heard],
                    [r["agent"], *(t["author"] for t, _ in heard)], [*(t["ref"] for t, _ in heard), act["ref"]],
                    {"tujuan": act["to"], "pesan": [{"event": t["ref"], "oleh": t["author"], "menyebut_tujuan": hit} for t, hit in heard]},
                    limit, ["perpindahan sudah direncanakan sendiri", "hanya ada dua tetangga, jadi kebetulan sering terjadi", "mengikuti isi pesan"],
                )
            )
        if own and before:
            found.append(
                candidate(
                    "kembali_ke_lokasi_yang_disebut_catatan", name, days + [t["day"] for t in own], [r["agent"]],
                    [*(t["ref"] for t in own), act["ref"]],
                    {"tujuan": act["to"], "terakhir_di_sana_hari": before[-1], "catatan_hari_yang_sama": any(t["day"] == r["day"] for t in own)},
                    limit, ["catatan hanya melaporkan tetangga", "berkeliling cincin tanpa tujuan tertentu", "memakai ingatan tentang lokasi itu"],
                )
            )
    return found
