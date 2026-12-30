"""Pengamat offline Natural. Hanya membaca berkas yang disebut, menulis satu folder hasil baru.

python analisis.py (--history F | --world F | --events F) --from-day N --to-day N --out FOLDER
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import sqlite3
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import metrik
from metrik import MISSING, SOURCE, VERSION, Ev, absent

from first_commit.netguard import offline

SCHEMA = "analisis-natural-1"
POPULATION = 10
KNOWN_RULES = frozenset(f"natural-{n}" for n in range(1, 6))
NAME = re.compile(r"[A-Za-z0-9_.:/@-]{1,160}")
REASON = re.compile(r"[a-z0-9_,.]{1,160}")
SIDE_FILES = ("-wal", "-shm", "-journal")
MANIFEST_KEYS = ("run_id", "world_id", "created_at", "rules_version", "prompt_version", "adapter_version", "provider_id", "pricing_version")
CONFIG_KEYS = ("seed", "mode", "model_id", "days", "refill", "option_order", "population")
LIMITS = (
    "Satu dunia dan satu seed. Jawaban model tidak tetap, jadi angka ini tidak menunjukkan sebab-akibat.",
    "Niat, motif dan pemahaman isi pesan tidak direkam dan tidak disimpulkan.",
    "Kandidat adalah bahan tinjauan manual, bukan temuan.",
    "Ini bukan evaluasi resmi pilot. Penilaian resmi hanya keluaran evaluasi.py atas hari 1 sampai 72.",
)


class Rejected(Exception):
    pass


@dataclass
class Data:
    kind: str
    identity: dict[str, Any]
    rows: list[dict[str, Any]]
    messages: list[dict[str, Any]]
    events: list[Ev] | None = None
    texts: list[dict[str, Any]] = field(default_factory=list)
    gaps: dict[str, dict[str, Any]] = field(default_factory=dict)
    quality: dict[str, Any] = field(default_factory=dict)


def digest(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def clean(name: Any) -> str:
    if not isinstance(name, str) or not NAME.fullmatch(name):
        raise Rejected("ada ID yang bentuknya tidak dikenal di sumber")
    return name


def reason_code(value: Any) -> str | None:
    if value is None:
        return None
    return value if isinstance(value, str) and REASON.fullmatch(value) else "alasan_tidak_dikenal"


def load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, ValueError) as error:
        raise Rejected(f"{path.name} bukan JSON yang utuh: {type(error).__name__}") from None


def check_input(path: Path, kind: str) -> Path:
    if not path.is_file():
        raise Rejected(f"{path.name or path} bukan berkas. Sebut satu berkas secara eksplisit")
    path = path.resolve()
    beside = {p.name for p in path.parent.iterdir()}
    if kind == "world":
        if side := sorted(path.name + s for s in SIDE_FILES if path.name + s in beside):
            raise Rejected(f"{path.name} punya {', '.join(side)}. Itu bisa run aktif, pakai salinan konsisten di folder lain")
        if beside & {"manifest.json", "natural_history.json"}:
            raise Rejected(f"{path.name} masih di dalam folder run. Salin berkas itu saja ke folder lain")
    elif "world.sqlite" in beside:
        raise Rejected(f"{path.name} masih di dalam folder run. Salin ke folder lain dahulu")
    return path


def check_output(out: Path, inputs: list[Path]) -> Path:
    out = out.resolve()
    for source in inputs:
        if out == source or out == source.parent or source.parent in out.parents or out in source.parents:
            raise Rejected("folder hasil tidak boleh sama, berada di dalam, atau memuat folder masukan")
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise Rejected("folder hasil sudah berisi. Pakai folder baru")
    if any((parent / "world.sqlite").exists() for parent in (out, *out.parents)):
        raise Rejected("folder hasil berada di dalam folder run")
    return out


def identity_of(body: dict[str, Any]) -> dict[str, Any]:
    config = body.get("config") or {}
    if body.get("world_kind") != "natural":
        raise Rejected("manifest bukan dunia natural")
    if body.get("rules_version") not in KNOWN_RULES:
        raise Rejected(f"aturan {reason_code(body.get('rules_version'))} belum didukung alat ini")
    return {key: body.get(key) for key in MANIFEST_KEYS} | {key: config.get(key) for key in CONFIG_KEYS}


def unique(names: list[Any], what: str) -> None:
    if again := sorted(str(name) for name, count in Counter(names).items() if count > 1):
        raise Rejected(f"{what} ganda di sumber: {', '.join(again[:5])}")


def read_history(path: Path, last: int) -> Data:
    body = load_json(path)
    source = body.get("rows") if isinstance(body, dict) else None
    if not isinstance(source, list) or not source:
        raise Rejected(f"{path.name} tidak memuat rows")
    try:
        unique([(r["day"], r["agent_id"]) for r in source], "baris hari dan individu")
        unique([r["event_id"] for r in source], "event")
        runs, worlds = {r["run_id"] for r in source}, {r["world_id"] for r in source}
        if len(runs) != 1 or len(worlds) != 1:
            raise Rejected("sumber mencampur lebih dari satu run atau dunia")
        rows = [history_row(r) for r in source if r["day"] <= last]
    except (KeyError, TypeError, AttributeError, ValueError) as error:
        raise Rejected(f"bentuk baris tidak dikenal: {type(error).__name__} {error}") from None
    prompts = sorted({r["prompt"] for r in rows if r["prompt"]})
    models = sorted({r["model"] for r in rows if r["model"]})
    rows.sort(key=lambda r: (r["day"], r["agent"]))
    jumps = trace_places(rows)
    gaps = {
        "teks_terlalu_panjang": absent(SOURCE, "ukuran teks tidak ada di ekspor ringkas"),
        "stok_lokasi": absent(SOURCE, "stok, pertumbuhan dan pelapukan tidak ada di ekspor ringkas"),
        "penutupan_rencana": absent(SOURCE, "plan_closed tidak ada di ekspor ringkas"),
        "token": absent(SOURCE, "token tidak ada di ekspor ringkas"),
        "penerima_pesan": absent(SOURCE, "penerima hanya diketahui bila pesan muncul di daftar tersedia penerima"),
        "versi_aturan": absent(SOURCE, "versi aturan hanya ada di manifest, beri --manifest"),
    }
    identity = {
        "run_id": clean(runs.pop()), "world_id": clean(worlds.pop()),
        "prompt_version": prompts, "model_version": models,
    }
    return Data("ekspor_ringkas", identity, rows, history_messages(source, rows, last), gaps=gaps, quality={"lokasi_tidak_sinambung": jumps})


def history_row(r: dict[str, Any]) -> dict[str, Any]:
    done, choice, seen, cost = r["execution"], r["decision"], r["exposure"], r["cost"]
    act = None
    if done:
        change = done["changes"]
        carried = [item for item, qty in (change.get("carrying") or {}).items() if qty]
        order = re.fullmatch(r"d\d+-act-\d+-(\d+)", done["event_id"])
        act = {
            "ref": clean(done["event_id"]), "order": int(order[1]) if order else None, "kind": clean(done["kind"]),
            "status": clean(done["status"]), "reason": reason_code(done["reason"]), "from": clean(done["from_place"]),
            "to": change.get("place_id") or done["from_place"], "plan_id": done["plan_id"], "step": done["step"],
            "item": carried[0] if done["kind"] in ("take", "drop") and carried else None,
        }
    now = cost and cost["now"]
    settled = isinstance(now, dict) and now.get("status") in ("settled", "released")
    return {
        "day": r["day"], "agent": clean(r["agent_id"]), "eligible": r["eligible"], "decision_id": r["decision_id"],
        "outcome": r["request_outcome"], "valid": bool(choice and choice["valid"]), "reason": reason_code(choice and choice["reason"]),
        "too_long": None, "too_long_gap": absent(SOURCE, "ukuran teks tidak ada di ekspor ringkas"),
        "triggers": [*r["agent_triggers"], *r["protocol_triggers"]], "source": r["action_source"], "day_status": r["day_status"],
        "act": act, "present": seen["present"] if seen["observation_id"] else None, "place": None,
        "goal_ops": [c["op"] for c in r["personal"] if "-g" in c["id"]], "note_ops": [c["op"] for c in r["personal"] if "-n" in c["id"]],
        "cost": cost and {"then": cost["then"]["cost_ae"], "reserved": cost["then"]["reserved_ae"], "final": now["final_ae"] if settled else None},
        "tokens": None, "body_bytes": None, "sent": sent_flag(r["request_outcome"], seen["delivery"]),
        "energy_seen": r.get("energy_seen_ae"), "energy_end": r.get("energy_end_ae"),
        "prompt": seen["prompt_version"], "model": choice and choice["model_version"],
        "available": seen["available"], "loaded": seen["sent"],
    }


def sent_flag(outcome: str | None, delivery: str | None) -> bool | None:
    if delivery is not None:
        return delivery in ("terkirim", "tidak_pasti")
    if outcome in metrik.ANSWERED:
        return True
    return False if outcome in ("budget_denied", "local_block", None) else None


def trace_places(rows: list[dict[str, Any]]) -> list[str]:
    """Satu tindakan per hari, jadi asal tindakan adalah lokasi pagi. Tidak menyambung hari yang hilang."""
    jumps = []
    for agent in sorted({r["agent"] for r in rows}):
        mine = [r for r in rows if r["agent"] == agent]
        place, before = None, None
        for r in mine:
            if before is not None and r["day"] != before + 1:
                place = None
            if r["act"]:
                if place not in (None, r["act"]["from"]):
                    jumps.append(f"{agent} hari {r['day']}")
                r["place"], place = r["act"]["from"], r["act"]["to"]
            else:
                r["place"] = place
            before = r["day"]
        for earlier, later in zip(mine[-2::-1], mine[:0:-1]):
            if earlier["place"] is None and not earlier["act"] and later["day"] == earlier["day"] + 1:
                earlier["place"] = later["place"]
    return jumps


def history_messages(source: list[dict], rows: list[dict], last: int) -> list[dict[str, Any]]:
    found = {}
    for r in sorted(rows, key=lambda r: (r["day"], r["act"]["order"] or 0 if r["act"] else 0)):
        if r["act"] and r["act"]["kind"] == "say" and r["act"]["status"] == "done":
            name = f"pesan-{r['agent']}-d{r['day']:03d}"
            found[name] = message(name, r["agent"], None, r["day"], r["act"]["ref"], True)
    for r in rows:
        for name in r["available"]:
            if name in found and r["agent"] != found[name]["sender"]:
                found[name]["recipient"] = r["agent"]
                found[name]["available_day"] = found[name]["available_day"] or r["day"]
                if name in r["loaded"]:
                    found[name]["context_day"] = found[name]["context_day"] or r["day"]
    return list(found.values())


def message(name: str, sender: str, recipient: str | None, day: int, ref: str, known: bool) -> dict[str, Any]:
    return {
        "id": clean(name), "sender": sender, "recipient": recipient, "day": day, "ref": ref,
        "available_day": None, "context_day": None, "context_known": known,
    }


def read_world(path: Path, last: int, allow_text: bool) -> Data:
    db = sqlite3.connect(f"{path.as_uri()}?mode=ro&immutable=1", uri=True)
    try:
        db.execute("PRAGMA query_only=1")
        manifest = json.loads(db.execute("SELECT value FROM meta WHERE key = 'manifest'").fetchone()[0])
        identity = identity_of(manifest)
        raw = [json.loads(body) for (body,) in db.execute("SELECT body FROM events ORDER BY seq")]
        usage = {
            decision: json.loads(found) if found else None
            for decision, found in db.execute("SELECT decision_id, json_extract(result, '$.usage') FROM journal WHERE result IS NOT NULL")
        }
    except (sqlite3.Error, TypeError, ValueError) as error:
        raise Rejected(f"{path.name} tidak dapat dibaca sebagai dunia: {type(error).__name__}") from None
    finally:
        db.close()
    unique([e["event_id"] for e in raw], "event")
    if [e["seq"] for e in raw] != list(range(1, len(raw) + 1)):
        raise Rejected("urutan event berlubang")
    if {e["world_id"] for e in raw} != {identity["world_id"]}:
        raise Rejected("sumber mencampur lebih dari satu dunia")
    events = [Ev(clean(e["event_id"]), e["seq"], e["day"], e["kind"], e["payload"], e["cause_id"]) for e in raw]
    return from_events("event_lengkap", identity, events, last, allow_text, usage)


def read_excerpt(path: Path, last: int, allow_text: bool) -> Data:
    body = load_json(path)
    if not isinstance(body, list) or not body or not all(isinstance(e, dict) and {"day", "kind", "p"} <= set(e) for e in body):
        raise Rejected(f"{path.name} bukan daftar potongan event")
    times = [e.get("at") for e in body]
    if [e["day"] for e in body] != sorted(e["day"] for e in body) or (None not in times and times != sorted(times)):
        raise Rejected("urutan potongan event tidak menaik")
    events = [Ev(f"baris-{i:05d}", i, e["day"], e["kind"], e["p"], None) for i, e in enumerate(body, 1)]
    identity = {key: None for key in (*MANIFEST_KEYS, *CONFIG_KEYS)}
    prompts = {e.p.get("prompt_version") for e in events if e.kind == "decision_made"} - {None}
    models = {e.p.get("model_version") for e in events if e.kind == "decision_made"} - {None}
    identity |= {"prompt_version": sorted(prompts), "model_version": sorted(models)}
    data = from_events("potongan_event", identity, events, last, allow_text, {})
    data.gaps["identitas_run"] = absent(SOURCE, "run_id, world_id dan versi aturan tidak ada di potongan event")
    data.gaps["event_id"] = absent(SOURCE, "event_id, seq dan cause_id tidak ada. Rujukan baris-N adalah posisi di berkas, bukan ID event")
    return data


NEEDED = {
    "pemicu": ("turns_opened", "pemicu kesempatan dan pemicu penutupan rencana"),
    "penutupan_hari": ("day_closed", "pencocokan arus harian dengan catatan dunia"),
}


def from_events(kind: str, identity: dict, events: list[Ev], last: int, allow_text: bool, usage: dict) -> Data:
    closed = Counter(e.day for e in events if e.kind == "agent_day")
    unfinished = sorted(d for d in {e.day for e in events} if closed[d] < POPULATION)
    events = [e for e in events if e.day <= last and closed[e.day] >= POPULATION]
    for name in ("agent_day", "decision_made", "action_done", "observation_frozen"):
        unique([(e.day, e.p["agent_id"]) for e in events if e.kind == name], name)
    unique([e.p["attempt_id"] for e in events if e.kind == "attempt_recorded"], "permintaan")
    kinds = {e.kind for e in events}
    gaps = {name: absent(SOURCE, f"{event} tidak ada, sehingga {why} tidak tersedia") for name, (event, why) in NEEDED.items() if event not in kinds}
    rows, messages, texts = [], {}, []
    place: dict[str, str] = {}
    orders_match = True
    turn_known = "turns_opened" in kinds
    for day in sorted({e.day for e in events}):
        today = [e for e in events if e.day == day]
        by = {k: {e.p.get("agent_id") or e.p.get("owner_id"): e for e in today if e.kind == k} for k in ("observation_frozen", "decision_made", "attempt_recorded", "action_done", "agent_day")}
        turn = {t["agent_id"]: t for e in today if e.kind == "turns_opened" for t in e.p["turns"]}
        place |= {agent: clean(e.p["place_id"]) for agent, e in by["observation_frozen"].items()}
        morning = dict(place)
        wanted = [a for e in today if e.kind == "action_order" for a in e.p["order"]]
        orders_match &= not wanted or wanted == [e.p["agent_id"] for e in today if e.kind == "action_done"]
        for e in today:
            if e.kind == "message_sent":
                messages[e.p["message_id"]] = message(e.p["message_id"], clean(e.p["sender"]), clean(e.p["recipient"]), day, e.ref, "turns_opened" in kinds)
        for agent, e in sorted(by["agent_day"].items()):
            rows.append(event_row(e, agent, day, by, turn.get(agent) if turn_known else None, morning, usage))
            moved = by["action_done"].get(agent)
            if moved and moved.p["changes"].get("place_id"):
                place[agent] = moved.p["changes"]["place_id"]
        note_arrivals(messages, by, day)
        if allow_text:
            texts += [t for e in today if (t := text_of(e))]
    quality = {"hari_belum_ditutup_diabaikan": unfinished, "urutan_tindakan_cocok_dengan_undian": orders_match}
    if kind == "event_lengkap":
        gaps["biaya_akhir"] = absent(SOURCE, "penyelesaian akhir ada di ledger, yang tidak dibaca alat ini")
    else:
        gaps["konteks_permintaan"] = absent(SOURCE, "context tidak ada, sehingga pesan masuk permintaan dan ukuran permintaan tidak tersedia")
        gaps["token"] = absent(SOURCE, "usage tidak ada di potongan event")
        gaps["biaya_akhir"] = absent(SOURCE, "penyelesaian akhir ada di ledger, yang tidak dibaca alat ini")
    return Data(kind, identity, rows, list(messages.values()), events, texts, gaps, quality)


def event_row(e: Ev, agent: str, day: int, by: dict, turn: dict | None, morning: dict[str, str], usage: dict) -> dict[str, Any]:
    p = e.p
    made, bill, done, obs = (by[k].get(agent) for k in ("decision_made", "attempt_recorded", "action_done", "observation_frozen"))
    choice, context = made.p if made else {}, (made.p.get("context") or {}) if made else {}
    act = None
    if done:
        a, change = done.p, done.p["changes"]
        act = {
            "ref": done.ref, "order": done.order, "kind": clean(a["action"]["kind"]), "status": clean(a["status"]),
            "reason": reason_code(a["reason"]), "from": clean(a["from_place"]), "to": change.get("place_id") or a["from_place"],
            "plan_id": a["plan_id"], "step": a["step"], "item": a["action"].get("item"),
        }
    present = None
    if obs:
        here = morning.get(agent)
        present = [s["id"] for s in obs.p["present"]] if "present" in obs.p else sorted(a for a, where in morning.items() if where == here and a != agent)
    return {
        "day": day, "agent": clean(agent), "eligible": p["eligible"], "decision_id": p["decision_id"], "outcome": p["request_outcome"],
        "valid": bool(choice.get("valid")), "reason": reason_code(choice.get("reason")),
        "too_long": bool(choice["too_long"]) if "too_long" in choice else None,
        "too_long_gap": absent(VERSION, "ukuran teks baru dicatat sejak natural-4"),
        "triggers": [*turn["agent_triggers"], *turn["protocol_triggers"]] if turn else None,
        "source": p["action_source"], "day_status": p["day_status"], "act": act, "present": present, "place": morning.get(agent),
        "goal_ops": [], "note_ops": [],
        "cost": bill and {"then": bill.p["cost_ae"], "reserved": bill.p["reserved_ae"], "final": None},
        "tokens": usage.get(p["decision_id"]), "body_bytes": context.get("body_bytes"),
        "sent": sent_flag(p["request_outcome"], context.get("delivery")),
        "energy_seen": obs.p.get("energy_ae") if obs else None, "energy_end": p.get("energy_end_ae"),
        "prompt": choice.get("prompt_version"), "model": choice.get("model_version"),
        "available": [], "loaded": context.get("items_loaded") or [],
    }


def note_arrivals(messages: dict[str, dict], by: dict, day: int) -> None:
    for agent, obs in by["observation_frozen"].items():
        shown = {m["message_id"] for m in obs.p["messages"]} | set(obs.p["left_out"]) if "messages" in obs.p else None
        made = by["decision_made"].get(agent)
        context = (made.p.get("context") or {}) if made else {}
        loaded = context.get("items_loaded", []) if context.get("delivery") == "terkirim" else []
        for name, m in messages.items():
            if m["recipient"] == agent and m["day"] < day and (shown is None or name in shown):
                m["available_day"] = m["available_day"] or day
            if m["recipient"] == agent and name in loaded:
                m["context_day"] = m["context_day"] or day


def text_of(e: Ev) -> dict[str, Any] | None:
    if e.kind in ("goal_changed", "note_changed"):
        text, author = e.p["version"].get("text"), e.p["agent_id"]
    elif e.kind in ("message_sent", "mark_left"):
        text, author = e.p.get("text"), e.p.get("sender") or e.p.get("author")
    else:
        return None
    return {"ref": e.ref, "day": e.day, "author": author, "text": text, "message_id": e.p.get("message_id")} if text else None


def count_changes(data: Data) -> None:
    at = {(r["agent"], r["day"]): r for r in data.rows}
    for e in data.events or []:
        if e.kind in ("goal_changed", "note_changed"):
            at[e.p["agent_id"], e.day]["goal_ops" if e.kind == "goal_changed" else "note_ops"].append(clean(e.p["op"]))


def analyse(data: Data, first: int, last: int, frozen: int | None) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    count_changes(data)
    span, rows = (first, last), data.rows
    per_day = Counter(r["day"] for r in rows)
    full = {d for d, n in per_day.items() if n == POPULATION}
    missing = [d for d in range(first, last + 1) if d not in per_day]
    if not any(first <= d <= last for d in per_day):
        raise Rejected(f"tidak ada data pada hari {first} sampai {last}")
    broken = sorted(set(range(1, last + 1)) - full)
    world, plans = data.gaps.get("stok_lokasi"), None
    if data.events is not None:
        world = metrik.fold_world(data.events, last)
        if broken:
            data.gaps["rencana"] = absent(MISSING, f"rencana hanya dapat ditelusuri dari hari 1 tanpa celah, hilang: {broken}")
        else:
            plans = metrik.plan_list(data.events, rows, span)
    frozen = last if frozen is None else frozen
    net = metrik.network(rows, data.messages, span, frozen)

    def part(span: tuple[int, int]) -> dict[str, Any]:
        inside = (max(span[0], first), min(span[1], last))
        found = metrik.summary(rows, data.messages, plans, world, inside, full)
        return {**found, "blok": list(span), "lengkap": found["lengkap"] and inside == span}

    def parts(size: int) -> list[dict[str, Any]]:
        return [part(s) for s in metrik.block_spans(first, last, size)]

    metrics = {
        "skema": SCHEMA,
        "sumber": data.kind,
        "jendela": list(span),
        "agregat": metrik.summary(rows, data.messages, plans, world, span, full),
        "blok_5_hari": parts(metrik.SHORT),
        "blok_24_hari": parts(metrik.LONG),
        "rencana_per_id": plans if plans is not None else data.gaps.get("rencana") or data.gaps["penutupan_rencana"],
        "jaringan": net,
        "kualitas": {
            **data.quality,
            "hari_hilang": missing,
            "hari_dengan_baris_kurang": {str(d): POPULATION - n for d, n in sorted(per_day.items()) if first <= d <= last and n != POPULATION},
            "ketidaksesuaian_stok": world.get("ketidaksesuaian", world),
        },
        "tidak_tersedia": data.gaps,
    }
    found = [*metrik.opened_rooms(world, rows, data.messages, span), *metrik.social_candidates(net, data.messages)]
    if plans is not None:
        found += metrik.broken_plans(plans)
    if data.texts:
        places = {e.p["place_id"] for e in data.events if e.kind == "observation_frozen"}
        found += metrik.text_candidates(data.texts, rows, data.messages, places, span)
    return metrics, sorted(found, key=lambda c: (c["jenis"], c["hari_awal"], c["hari_akhir"], c["id"]))


def value(found: Any, digits: int = 1, percent: bool = False) -> str:
    if not isinstance(found, dict):
        return str(found)
    if "pembilang" in found:
        if found["nilai"] is None:
            return f"{found['pembilang']}/{found['penyebut']} (tidak terdefinisi)"
        shown = f"{100 * found['nilai']:.{digits}f}%" if percent else f"{found['nilai']:.{digits}f}"
        return f"{found['pembilang']}/{found['penyebut']} = {shown}"
    if "kode" in found:
        return f"tidak tersedia ({found['kode']})"
    return ", ".join(f"{k} {v}" for k, v in found.items()) or "tidak ada"


HEADLINES = (
    ("Hari-individu", lambda m: value(m["giliran"]["hari_individu"])),
    ("Kesempatan", lambda m: value(m["giliran"]["kesempatan"])),
    ("Dijawab per kesempatan", lambda m: value(m["giliran"]["dijawab"], percent=True)),
    ("Sah per dijawab", lambda m: value(m["giliran"]["sah"], percent=True)),
    ("Tertunda per kesempatan", lambda m: value(m["giliran"]["tertunda"], percent=True)),
    ("Tanpa jawaban lain per kesempatan", lambda m: value(m["giliran"]["tanpa_jawaban"], percent=True)),
    ("Tindakan keputusan baru", lambda m: value(m["giliran"]["tindakan_keputusan_baru"])),
    ("Tindakan otomatis", lambda m: value(m["giliran"]["tindakan_otomatis"])),
    ("Tidak sah dengan langkah otomatis hari itu", lambda m: value(m["giliran"]["kesempatan_tidak_sah_dengan_langkah_otomatis"])),
    ("Tidur", lambda m: value(m["giliran"]["tidur"])),
    ("Rencana dibuka", lambda m: value(m["rencana"]["dibuka"])),
    ("Rencana ditutup", lambda m: value(m["rencana"]["ditutup_per_alasan"])),
    ("Rencana masih aktif di batas", lambda m: value(m["rencana"]["masih_aktif_di_batas"])),
    ("Tindakan pengganti rencana", lambda m: value(m["rencana"]["tindakan_pengganti"])),
    ("Langkah rencana berhasil", lambda m: value(m["rencana"]["langkah_berhasil"], percent=True)),
    ("Penempatan berhasil", lambda m: value(m["ekologi"]["penempatan"], percent=True)),
    ("Gagal, penuh sejak pengamatan", lambda m: value(m["ekologi"]["gagal_penuh_sejak_pengamatan"])),
    ("Gagal, penuh baru saat eksekusi", lambda m: value(m["ekologi"]["gagal_penuh_baru_saat_eksekusi"])),
    ("Berhasil dengan ruang sejak pagi", lambda m: value(m["ekologi"]["berhasil_dengan_ruang_sejak_pagi"])),
    ("Berhasil setelah individu lain mengambil", lambda m: value(m["ekologi"]["berhasil_setelah_pengambilan"])),
    ("Pesan terkirim per usaha", lambda m: value(m["komunikasi"]["terkirim"], percent=True)),
    ("Pesan masuk konteks penerima", lambda m: value(m["komunikasi"]["masuk_konteks"], percent=True)),
    ("Pasangan berkirim pesan", lambda m: f"{m['komunikasi']['pasangan_unik']}, dua arah {m['komunikasi']['pasangan_dua_arah']}"),
    ("Biaya diketahui saat kejadian (Æ)", lambda m: value(m["biaya"]["diketahui_saat_kejadian_ae"])),
    ("Biaya belum diketahui saat kejadian", lambda m: value(m["biaya"]["belum_diketahui_saat_kejadian"])),
    ("Æ per kesempatan", lambda m: value(m["biaya"]["per_kesempatan"])),
    ("Æ per keputusan terkirim", lambda m: value(m["biaya"]["per_keputusan_terkirim"])),
    ("Æ per jawaban sah", lambda m: value(m["biaya"]["per_jawaban_sah"])),
    ("Reservasi (Æ)", lambda m: value(m["biaya"]["reservasi_ae"])),
    ("Ukuran permintaan (byte)", lambda m: value(m["biaya"]["ukuran_permintaan_byte"])),
)


def table(head: list[str], lines: list[list[Any]]) -> list[str]:
    return ["| " + " | ".join(head) + " |", "|" + "---|" * len(head), *("| " + " | ".join(map(str, line)) + " |" for line in lines), ""]


def label(m: dict[str, Any]) -> str:
    return f"{m['hari'][0]}-{m['hari'][1]}" + ("" if m["lengkap"] else " (belum lengkap)")


def render(metrics: dict[str, Any], identity: dict[str, Any], candidates: list[dict[str, Any]]) -> str:
    whole, first_last = metrics["agregat"], "{}-{}".format(*metrics["jendela"])
    lines = [f"# Analisis Natural hari {first_last}", "", f"Sumber: {metrics['sumber']}, dunia {identity.get('world_id') or 'tidak diketahui'}, seed {identity.get('seed') if identity.get('seed') is not None else 'tidak tercatat di sumber'}.", ""]
    lines += [f"- {text}" for text in LIMITS] + [""]
    if not whole["lengkap"]:
        lines += [f"**Jendela tidak lengkap.** {json.dumps(metrics['kualitas'], ensure_ascii=False)}", ""]
    lines += ["## Agregat", "", *table(["Metrik", "Nilai"], [[name, pick(whole)] for name, pick in HEADLINES])]
    picked = [h for h in HEADLINES if h[0] in ("Kesempatan", "Sah per dijawab", "Tindakan otomatis", "Penempatan berhasil", "Pesan terkirim per usaha", "Æ per keputusan terkirim", "Ukuran permintaan (byte)")]
    for size, name in ((5, "blok_5_hari"), (24, "blok_24_hari")):
        lines += [f"## Blok {size} hari", "", *table(["Hari", *(h[0] for h in picked)], [[label(m), *(pick(m) for _, pick in picked)] for m in metrics[name]])]
    lines += [
        "## Per individu", "",
        *table(
            ["Individu", "Kesempatan", "Sah", "Lokasi unik", "Pindah per hari", "Pesan", "Æ per keputusan terkirim", "Tindakan"],
            [
                [
                    p["individu"], p["giliran"]["kesempatan"], value(p["giliran"]["sah"], percent=True), value(p["lokasi_unik"]),
                    value(p["perpindahan"], 2), p["pesan_terkirim"], value(p["biaya"]["per_keputusan_terkirim"]), value(p["tindakan_per_jenis"]),
                ]
                for p in whole["individu"]
            ],
        ),
    ]
    net = metrics["jaringan"]
    lines += [
        "## Jaringan pesan", "",
        f"- Dibekukan pada hari {net['kelompok_dibekukan_pada_hari']}: {'; '.join(', '.join(g) for g in net['komponen']) or 'tidak ada'}",
        f"- Tanpa pesan: {', '.join(net['tanpa_pesan']) or 'tidak ada'}", "",
        "## Kandidat untuk ditinjau", "",
        *table(["Jenis", "Jumlah"], [[k, n] for k, n in metrik.tally(c["jenis"] for c in candidates).items()]),
        "## Tidak tersedia", "",
        *table(["Hal", "Kode", "Alasan"], [[name, gap["kode"], gap["alasan"]] for name, gap in sorted(metrics["tidak_tersedia"].items())]),
    ]
    return "\n".join(lines).rstrip() + "\n"


def compare(mine: tuple[dict, dict], other: Path) -> str:
    their_metrics, their_manifest = load_json(other / "metrics.json"), load_json(other / "manifest.json")
    metrics, manifest = mine
    if their_metrics.get("skema") != SCHEMA or their_metrics["jendela"] != metrics["jendela"]:
        raise Rejected("pembanding harus memakai skema dan jendela hari yang sama")
    sides = [(their_manifest, their_metrics), (manifest, metrics)]
    names = [f"{m['identitas'].get('world_id') or m['sumber'][0]['nama']}" for m, _ in sides]
    keys = ("rules_version", "prompt_version", "model_id", "model_version", "seed", "refill")
    lines = [
        "# Perbandingan pada jendela yang sama", "", "Dua dunia dengan versi berbeda. Tidak ada kesimpulan sebab-akibat dari tabel ini.", "",
        *table(["Versi", *names], [[k, *(m["identitas"].get(k) or "tidak tercatat di sumber" for m, _ in sides)] for k in keys]),
        *table(["Metrik", *names], [[name, *(pick(m["agregat"]) for _, m in sides)] for name, pick in HEADLINES]),
    ]
    return "\n".join(lines).rstrip() + "\n"


def per_agent(metrics: dict[str, Any]) -> str:
    out = io.StringIO()
    names = (
        "individu", "blok", "hari_awal", "hari_akhir", "lengkap", "hari_individu", "kesempatan", "dijawab", "sah", "tertunda", "tanpa_jawaban",
        "tidur", "tindakan_keputusan_baru", "tindakan_otomatis", "berhasil", "gagal", "konflik", "lokasi_unik", "pindah_berhasil",
        "pesan_terkirim", "perubahan_tujuan", "perubahan_catatan", "permintaan_berbiaya", "biaya_diketahui_ae", "biaya_belum_diketahui",
        "reservasi_ae", "ae_per_keputusan_terkirim", "energi_akhir_ae",
    )
    sheet = csv.writer(out, lineterminator="\n")
    sheet.writerow(names)
    for kind, parts in (("semua", [metrics["agregat"]]), ("5_hari", metrics["blok_5_hari"]), ("24_hari", metrics["blok_24_hari"])):
        for part in parts:
            for p in part["individu"]:
                g, c, results = p["giliran"], p["biaya"], Counter()
                for by_status in p["giliran"]["hasil_tindakan"].values():
                    results.update(by_status)
                places, energy = p["lokasi_unik"], p["energi"].get("akhir_hari_terakhir_ae")
                sheet.writerow(
                    [
                        p["individu"], kind, *part["hari"], "ya" if part["lengkap"] else "tidak", g["hari_individu"], g["kesempatan"],
                        g["dijawab"]["pembilang"], g["sah"]["pembilang"], g["tertunda"]["pembilang"], g["tanpa_jawaban"]["pembilang"], g["tidur"],
                        g["tindakan_keputusan_baru"], g["tindakan_otomatis"], results["done"], results["failed"], results["conflict"],
                        places if isinstance(places, int) else "", p["perpindahan"]["pembilang"], p["pesan_terkirim"],
                        sum(p["perubahan_tujuan"].values()), sum(p["perubahan_catatan"].values()), c["permintaan_berbiaya"],
                        c["diketahui_saat_kejadian_ae"], c["belum_diketahui_saat_kejadian"], c["reservasi_ae"],
                        "" if c["per_keputusan_terkirim"]["nilai"] is None else c["per_keputusan_terkirim"]["nilai"],
                        energy if isinstance(energy, int) else "",
                    ]
                )
    return out.getvalue()


def pretty(body: Any) -> str:
    return json.dumps(body, ensure_ascii=False, indent=1, sort_keys=True, allow_nan=False) + "\n"


def run(args: argparse.Namespace) -> dict[str, str]:
    if not 1 <= args.from_day <= args.to_day:
        raise Rejected("rentang hari tidak sah")
    if args.group_day is not None and not args.from_day <= args.group_day <= args.to_day:
        raise Rejected("--group-day harus berada di dalam jendela, supaya tidak memakai data sesudahnya")
    kind = next(name for name in ("history", "world", "events") if getattr(args, name))
    if args.allow_text and kind == "history":
        raise Rejected("ekspor ringkas tidak memuat teks, jadi --allow-text tidak berlaku")
    source = check_input(getattr(args, kind), kind)
    inputs = [(kind, source)] + ([("manifest", check_input(args.manifest, "manifest"))] if args.manifest else [])
    out = check_output(args.out, [path for _, path in inputs])
    before = {path: digest(path) for _, path in inputs}
    if kind == "history":
        data = read_history(source, args.to_day)
    else:
        data = (read_world if kind == "world" else read_excerpt)(source, args.to_day, args.allow_text)
    if args.manifest:
        said = identity_of(load_json(inputs[1][1]))
        if any(data.identity.get(key) not in (None, said[key]) for key in ("run_id", "world_id")):
            raise Rejected("manifest milik run lain")
        data.identity |= {k: v for k, v in said.items() if k not in ("prompt_version",)} | {"prompt_version": said["prompt_version"]}
        for name in ("versi_aturan", "identitas_run"):
            data.gaps.pop(name, None)
    metrics, candidates = analyse(data, args.from_day, args.to_day, args.group_day)
    manifest = {
        "skema": SCHEMA,
        "alat": {name: digest(Path(__file__).with_name(name)) for name in ("analisis.py", "metrik.py")},
        "sumber": [
            {"peran": role, "nama": path.name, "bytes": path.stat().st_size, "sha256": before[path]} for role, path in inputs
        ],
        "jenis_sumber": data.kind,
        "baris_hari_individu": len(data.rows),
        "event_dibaca": len(data.events) if data.events is not None else None,
        "identitas": data.identity,
        "jendela": [args.from_day, args.to_day],
        "teks_dipindai": args.allow_text,
        "panggilan_api": 0,
        "batas_inferensi": list(LIMITS),
        "tidak_tersedia": metrics["tidak_tersedia"],
        "kualitas": metrics["kualitas"],
    }
    files = {
        "manifest.json": pretty(manifest),
        "metrics.json": pretty(metrics),
        "per_agent.csv": per_agent(metrics),
        "candidates.jsonl": "".join(json.dumps(c, ensure_ascii=False, sort_keys=True) + "\n" for c in candidates),
        "ringkasan.md": render(metrics, data.identity, candidates),
    }
    if args.compare:
        files["perbandingan.md"] = compare((metrics, manifest), args.compare)
    if any(digest(path) != before[path] for _, path in inputs):
        raise Rejected("berkas masukan berubah selama dibaca, hasil tidak ditulis")
    out.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        (out / name).write_text(text, encoding="utf-8", newline="\n")
    return files


def parser() -> argparse.ArgumentParser:
    found = argparse.ArgumentParser(description="Pengamat offline Natural. Hanya membaca, tanpa jaringan.")
    source = found.add_mutually_exclusive_group(required=True)
    source.add_argument("--history", type=Path, help="natural_history.json hasil ekspor")
    source.add_argument("--world", type=Path, help="salinan world.sqlite di luar folder run")
    source.add_argument("--events", type=Path, help="potongan event JSON tanpa event_id")
    found.add_argument("--manifest", type=Path, help="manifest.json run yang sama, untuk versi")
    found.add_argument("--from-day", type=int, required=True)
    found.add_argument("--to-day", type=int, required=True)
    found.add_argument("--out", type=Path, required=True, help="folder baru, sebaiknya di runs/ yang diabaikan Git")
    found.add_argument("--group-day", type=int, help="bekukan kelompok pesan pada hari ini, sisanya untuk lanjutan")
    found.add_argument("--allow-text", action="store_true", help="pindai teks agen untuk token lokasi, isinya tidak ditulis")
    found.add_argument("--compare", type=Path, help="folder hasil lain dengan jendela yang sama")
    return found


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        with offline():
            files = run(args)
    except Rejected as error:
        print(f"ditolak: {error}", file=sys.stderr)
        return 2
    print(f"selesai: {', '.join(files)} di {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
