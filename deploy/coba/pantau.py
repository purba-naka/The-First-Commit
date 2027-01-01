"""Pemantau dunia percobaan. Turunan pemantau pilot yang juga mengenal peta luas dan barang baru. Hanya membaca.

python3 pantau.py FOLDER_DUNIA LEDGER [--target 72] [--catatan-fd N] [--cetak dunia --ukuran 120x40]

Hanya memakai pustaka standar dan tidak mengimpor program, jadi bisa dipasang tanpa menyentuh dunia yang berjalan.
"""

import argparse
import json
import locale
import os
import sqlite3
import subprocess
import sys
import textwrap
import time
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

PAGES = ("dunia", "individu", "percakapan", "linimasa", "angka")
TITLES = {"dunia": "Dunia", "individu": "Individu", "percakapan": "Percakapan", "linimasa": "Linimasa", "angka": "Angka"}
SHORT = {"dunia": "Dunia", "individu": "Orang", "percakapan": "Pesan", "linimasa": "Hari", "angka": "Angka"}
THINGS = {"water": "air", "fiber": "serat", "wood": "kayu", "clay": "tanah liat", "stone": "batu"}
TOOLS = {"basket": "keranjang", "raft": "rakit", "jar": "kendi", "tool": "perkakas"}
NAMES = THINGS | TOOLS
BUILDINGS = {"workshop": "bengkel", "garden": "kebun", "bridge": "jembatan"}
LETTERS = {"basket": "K", "raft": "R", "jar": "N", "tool": "P"}
INITIALS = {"water": "a", "fiber": "s", "wood": "k", "clay": "l", "stone": "b"}

# Letak gambar tiap lokasi: kolom, baris. Setiap jalur jatuh pada satu garis lurus.
SPOTS = {
    "neru": (1, 0), "pola": (2, 0), "gimo": (3, 0), "osta": (4, 0), "lumi": (5, 0),
    "dako": (0, 1), "miru": (1, 1), "selo": (3, 1), "tavi": (3, 2), "hura": (5, 2), "vosa": (0, 3), "keti": (5, 3),
}
ROADS = (
    ("neru", "pola", "biasa"), ("pola", "gimo", "biasa"), ("osta", "lumi", "biasa"), ("dako", "miru", "biasa"), ("miru", "selo", "biasa"),
    ("neru", "miru", "biasa"), ("gimo", "selo", "biasa"), ("selo", "tavi", "biasa"), ("hura", "keti", "biasa"), ("vosa", "keti", "biasa"),
    ("tavi", "hura", "kering"), ("dako", "vosa", "kering"), ("gimo", "osta", "air"), ("lumi", "hura", "air"),
)
STROKES = {"biasa": ("─", "│", "jalan"), "kering": ("╌", "╎", "awas"), "air": ("≈", "≈", "water")}
COLORS = {"aksen": 80, "water": 75, "fiber": 114, "baik": 114, "awas": 221, "bahaya": 203, "wood": 173, "clay": 167, "stone": 250,
          "jejak": 227, "gerak": 80, "ucap": 213, "hadiah": 211, "bangun": 215, "jalan": 243}
FACES = {"g1": 81, "g2": 114, "g3": 221, "g4": 213, "g5": 209, "g6": 123, "g7": 156, "g8": 183, "g9": 180, "g0": 252}
MAP_WIDTH = 94
STEP_SECONDS, HOLD_SECONDS = 1.2, 0.8

# Satu tanda per jenis tindakan, dipakai di pita kegiatan.
MARKS = {
    "move": ("▶", "gerak"), "take": ("▲", "baik"), "drop": ("▼", "awas"), "combine": ("◆", "jejak"), "say": ("●", "ucap"),
    "observe": ("·", "dim"), "no_op": (" ", ""), "rest": ("z", "dim"), "leave_mark": ("■", "ucap"), "set_plan": ("≡", "aksen"),
    "give": ("♥", "hadiah"), "ask": ("?", "hadiah"), "build": ("▣", "bangun"),
}
MARK_NAMES = {"build": "bangun", "give": "beri", "ask": "minta", "move": "pindah", "take": "ambil", "drop": "taruh", "combine": "gabung", "say": "bicara", "set_plan": "rencana", "observe": "amati"}
REASONS = {
    "bawaan_penuh": "bawaan penuh", "lokasi_penuh": "lokasi penuh", "stok_kosong": "stok kosong", "keduluan": "keduluan yang lain",
    "butuh_satu_water": "butuh satu air", "butuh_satu_fiber": "butuh satu serat", "tidak_punya_barang": "tidak punya barangnya",
    "penerima_tidak_hadir": "penerima tidak hadir", "bukan_tetangga": "bukan lokasi tetangga", "terhalang_air": "terhalang air",
    "tidak_menghasilkan": "tidak menghasilkan apa-apa", "penerima_sudah_pergi": "penerima sudah pergi",
    "penerima_tidur": "penerima sedang tidur", "penerima_penuh": "bawaan penerima penuh",
    "tidak_ada_bangunan": "tidak ada bangunan di sini", "bangunan_sudah_jadi": "bangunan sudah jadi", "bahan_tidak_dibutuhkan": "bahan itu tidak dibutuhkan",
}
STATUSES = {
    "deferred": "tertunda, jatah energi kurang", "interrupted": "gangguan provider", "blocked": "permintaan ditutup",
    "invalid": "jawaban tidak sah", "resting": "tidur", "idle": "tidak ada tindakan",
}
PLAN_ENDS = {"replaced": "diganti", "cancelled": "dibatalkan", "plan_finished": "selesai", "plan_failed": "gagal"}
GOALS = {"create": "membuat tujuan", "revise": "mengubah tujuan", "pause": "menunda tujuan", "resume": "melanjutkan tujuan",
         "complete": "menyelesaikan tujuan", "abandon": "meninggalkan tujuan"}
FILE_OPS = {"add": "menulis di", "change": "mengubah baris di", "remove": "menghapus baris di", "open": "membuka", "merge": "menggabungkan baris di",
            "move": "memindahkan baris ke", "allocate": "menyusun kotak", "guide": "menulis ulang panduannya"}
REFUSED = {
    "berkas_penuh": "berkas penuh", "terlalu_banyak_berkas": "berkasnya sudah lima", "baris_tidak_ada": "baris itu tidak ada",
    "berkas_tidak_ada": "berkas itu tidak ada", "nama_berkas_tidak_sah": "nama berkas tidak sah", "teks_terlalu_panjang": "teks terlalu panjang",
    "teks_tidak_sah": "teks tidak sah", "bentuk_tidak_sah": "bentuknya tidak sah", "hanya_satu_open_atau_find": "sudah membuka atau mencari hari itu",
    "kotak_penuh": "kotaknya penuh", "kotak_tidak_ada": "kotak itu tidak ada", "nama_kotak_tidak_sah": "nama kotak tidak sah",
    "jatah_tidak_sah": "jumlah jatahnya melebihi batas", "sudah_di_kotak_itu": "barisnya sudah di kotak itu",
    "terlalu_banyak_perubahan": "terlalu banyak perubahan", "catatan_tidak_ada": "catatan itu tidak ada",
}
DRILLS = (("1", "Restart layanan", 3), ("2", "SIGKILL saat hari dibuka", 10), ("3", "Backup dan pemulihan", 20), ("4", "Ledger hilang", 20),
          ("5", "Reboot server", 30), ("6", "Tutup dan buka pengiriman", 40), ("7", "Jeda", 50), ("8", "Backup malam", 56))
HOLDS = {
    "selesai: batas": "dunia selesai, batas token tercapai", "selesai: hari": "dunia selesai, hari terakhir tercapai", "menunggu jatah": "menunggu jatah biaya harian, lanjut sendiri",
    "menunggu kuota": "menunggu kuota panggilan", "router menolak": "penyedia model menolak, dicoba lagi sendiri",
}
HELD = Path("/run/first-commit-coba-jeda")
ZONE = timezone(timedelta(hours=7))
Line = list[tuple[str, str]]


def clean(text: object) -> str:
    """Teks individu berasal dari model. Karakter kendali dibuang supaya tidak bisa memerintah terminal."""
    return "".join(c if c.isprintable() else " " for c in str(text))


def wide(text: str) -> int:
    return sum(0 if unicodedata.combining(c) else 2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in text)


def cut(text: str, width: int) -> str:
    if wide(text) <= width:
        return text
    kept, used = "", 0
    for c in text:
        size = wide(c)
        if used + size > width - 1:
            break
        kept, used = kept + c, used + size
    return kept + "…" if width > 0 else ""


def pad(text: str, width: int) -> str:
    text = cut(text, width)
    return text + " " * (width - wide(text))


def size_of(line: Line) -> int:
    return sum(wide(text) for text, _ in line)


def fit(line: Line, width: int) -> Line:
    found, left = [], width
    for text, style in line:
        if left <= 0:
            break
        text = cut(text, left)
        found.append((text, style))
        left -= wide(text)
    return found + ([(" " * left, "")] if left > 0 else [])


def wrap(text: str, width: int, first: Line, style: str = "") -> list[Line]:
    """Baris pertama diawali first, baris berikutnya menjorok sejauh itu."""
    indent = size_of(first)
    parts = textwrap.wrap(clean(text), max(10, width - indent)) or [""]
    return [[*first, (parts[0], style)], *([(" " * indent, ""), (p, style)] for p in parts[1:])]


def clock(moment: float) -> str:
    return datetime.fromtimestamp(moment, ZONE).strftime("%H:%M")


def when(moment: float) -> str:
    return datetime.fromtimestamp(moment, ZONE).strftime("%d/%m %H:%M")


def seconds(text: str) -> float:
    return datetime.fromisoformat(text).timestamp()


def pile_text(pile: dict) -> str:
    return ", ".join(f"{NAMES.get(k, clean(k))} {n}" for k, n in pile.items() if n) or "-"


class Canvas:
    """Kisi huruf berwarna. Yang digambar belakangan menimpa yang lama."""

    def __init__(self, width: int, height: int):
        self.width, self.height = width, height
        self.cells = [[(" ", "")] * width for _ in range(height)]

    def put(self, x: int, y: int, text: str, style: str = "") -> int:
        for c in text:
            if 0 <= y < self.height and 0 <= x < self.width:
                self.cells[y][x] = (c, style)
            x += 1
        return x

    def lines(self) -> list[Line]:
        found = []
        for row in self.cells:
            line: Line = []
            for c, style in row:
                if line and line[-1][1] == style:
                    line[-1] = (line[-1][0] + c, style)
                else:
                    line.append((c, style))
            found.append(line)
        return found


def pips(pile: dict, room: int, width: int) -> Line:
    """Satu kotak per unit, berwarna menurut barangnya. Tempat kosong berupa titik."""
    units = [thing for thing, n in pile.items() for _ in range(n)]
    shown = units[: width - 1] if len(units) > width else units
    line: Line = [("■", thing) for thing in shown]
    if len(units) > width:
        line.append(("+", "bold"))
    return line + [("·" * max(0, min(room, width) - len(line)), "dim")]


def token_style(name: str) -> str:
    return f"g{int(name[1:]) % 10}" if name[1:].isdigit() else "bold"


def action_text(action: dict, changes: dict | None = None) -> str:
    kind, changes = action.get("kind"), changes or {}
    thing = NAMES.get(action.get("item"), clean(action.get("item")))
    if kind == "take":
        qty = (changes.get("carrying") or {}).get(action["item"], 1)
        return f"mengambil {f'{qty} ' if qty > 1 else ''}{thing}"
    if kind == "combine":
        made = (changes.get("tool") or {}).get("kind")
        return f"menggabungkan {' + '.join(NAMES.get(i, clean(i)) for i in action['items'])}" + (f" menjadi {NAMES[made].upper()}" if made else "")
    if kind == "build":
        return f"memasang {thing} ke bangunan"
    if kind == "give":
        return f"memberi {thing} ke {clean(action['target_id'])}"
    if kind == "ask":
        return f"meminta {thing} dari {clean(action['target_id'])}"
    if kind == "move" and "to" in action:
        return f"pindah ke {clean(action['to'])}"
    if kind == "drop":
        return f"menaruh {thing}"
    if kind == "move":
        goal = changes.get("place_id")
        return f"pindah {action['steps']} langkah {'maju' if action['direction'] > 0 else 'mundur'}" + (f" ke {goal}" if goal else "")
    if kind == "rest":
        return f"tidur {action['days']} hari"
    if kind == "say":
        return f"berkata ke {clean(action['target_id'])}: {clean(action['text'])}"
    if kind == "leave_mark":
        return f"meninggalkan tanda: {clean(action['text'])}"
    if kind == "set_plan":
        return f"menyusun rencana {len(action['steps'])} langkah: {', '.join(action_text(s) for s in action['steps'])}"
    return {"observe": "mengamati", "no_op": "memilih diam", "cancel_plan": "membatalkan rencana",
            "continue_plan": "melanjutkan rencana"}.get(kind, clean(kind))


class World:
    """Salinan di memori. Event dibaca bertahap, dengan koneksi baca-saja yang langsung ditutup."""

    def __init__(self, folder: Path, ledger: Path, notes_fd: int | None = None, before: Path | None = None):
        self.folder, self.ledger_path, self.notes_fd = folder, ledger, notes_fd
        self.seq, self.state, self.manifest = 0, {}, {}
        self.day, self.closed, self.first_at, self.read_at = 0, 0, None, 0.0
        self.feed: list[dict] = []
        self.messages: dict[str, dict] = {}
        self.marks: dict[str, dict] = {}
        self.notes: dict[str, list[dict]] = defaultdict(list)
        self.nature: dict[int, list[str]] = defaultdict(list)
        self.outcomes: dict[int, Counter] = defaultdict(Counter)
        self.kinds: Counter = Counter()
        self.costs: dict[int, dict[str, int]] = defaultdict(dict)
        self.now: dict | None = None
        self.days: dict[int, dict] = {}
        self.moves: dict[int, dict[str, tuple[str, str]]] = defaultdict(dict)
        self.did: dict[str, dict[int, tuple[str, str]]] = defaultdict(dict)
        self.first_visit: dict[tuple[str, str], int] = {}
        self.gifts: list[dict] = []
        self.asks: list[dict] = []
        self.ledger: dict = {}
        self.log: list[str] = []
        self.next_at, self.service, self.service_at, self.trouble = None, "", 0.0, ""
        self.over, self.held = False, ""
        self.before, self.joined = before, None

    def _rows(self, path: Path, *queries: tuple) -> list[list[tuple]]:
        db = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True, timeout=2)
        try:
            return [db.execute(sql, args).fetchall() for sql, args in queries]
        finally:
            db.close()

    def refresh(self) -> None:
        try:
            self._refresh()
            self.trouble, self.read_at = "", time.time()
        except (sqlite3.Error, OSError, ValueError, KeyError, IndexError, TypeError) as error:
            self.trouble = f"data belum terbaca ({type(error).__name__}), menampilkan yang terakhir" if self.read_at else (
                f"dunia belum bisa dibaca: {clean(error)}"
            )

    def _refresh(self) -> None:
        if not (self.folder / "world.sqlite").is_file():
            raise FileNotFoundError(f"{self.folder.name} belum ada")
        if self.before and self.joined is None:
            self._read_before()
        meta, events, checkpoint, begin = self._rows(
            self.folder / "world.sqlite",
            ("SELECT value FROM meta WHERE key = 'manifest'", ()),
            ("SELECT seq, body, recorded_at FROM events WHERE seq > ? ORDER BY seq", (self.seq,)),
            ("SELECT day, body FROM checkpoints ORDER BY day DESC LIMIT 1", ()),
            ("SELECT body FROM checkpoints WHERE ? = 0 ORDER BY day LIMIT 1", (self.seq,)),
        )
        if begin and (self.now is None or self.joined) and not self.seq:
            self.now = morning(json.loads(begin[0][0]))
        self.manifest = json.loads(meta[0][0])
        if checkpoint and (not self.state or checkpoint[0][0] != self.closed):
            self.state, self.closed = json.loads(checkpoint[0][1]), checkpoint[0][0]
        for seq, body, at in events:
            self._read(json.loads(body), seconds(at))
            self.seq = seq
        status = self.folder / "keeper.json"
        said = json.loads(status.read_text(encoding="utf-8")) if status.is_file() else {}
        due, note = said.get("next_at"), clean(said.get("note") or "")
        self.over = note.startswith("selesai")
        self.held = "" if note.startswith(("menunggu hari berikutnya", "hari ")) else HOLDS.get(" ".join(note.split()[:2]).rstrip(","), note)
        self.next_at = seconds(due) if due else None
        self._read_ledger()
        self._read_log()
        if time.time() - self.service_at > 15:
            self.service, self.service_at = service_state(), time.time()

    def _read_before(self) -> None:
        """Hari-hari sebelum dunia ini dilanjutkan dengan aturan baru, dari database induknya."""
        begin, events = self._rows(
            self.before, ("SELECT body FROM checkpoints ORDER BY day LIMIT 1", ()), ("SELECT body, recorded_at FROM events ORDER BY seq", ())
        )
        self.now = morning(json.loads(begin[0][0]))
        for body, at in events:
            self._read(json.loads(body), seconds(at))
        self.joined = self.day

    def _read_ledger(self) -> None:
        if not self.ledger_path.is_file():
            self.ledger = {}
            return
        run = self.manifest["run_id"]
        rows, stop, anomalies = self._rows(
            self.ledger_path,
            ("SELECT r.status, COUNT(*), COALESCE(SUM(s.actual_ae), 0), SUM(r.reserved_ae) FROM reservations r "
             "LEFT JOIN settlements s USING (attempt_id) WHERE r.run_id = ? GROUP BY r.status", (run,)),
            ("SELECT value FROM control WHERE key = 'stop_paid'", ()),
            ("SELECT kind, detail FROM anomalies WHERE resolution IS NULL", ()),
        )
        waiting = [r for r in rows if r[0] in ("reserved", "sent", "unknown")]
        self.ledger = {
            "final": sum(r[2] for r in rows), "held": sum(r[3] for r in waiting), "unclear": sum(r[1] for r in waiting),
            "bills": sum(r[1] for r in rows), "stop": stop[0][0] if stop else None, "anomalies": anomalies,
        }

    def _read_log(self) -> None:
        if self.notes_fd is None:
            return
        size = os.fstat(self.notes_fd).st_size
        os.lseek(self.notes_fd, max(0, size - 200_000), os.SEEK_SET)
        data = os.read(self.notes_fd, 200_000)
        self.log = [clean(line) for line in data.decode("utf-8", "replace").splitlines() if line.strip()]

    def _add(self, event: dict, at: float, agent: str, text: str, style: str = "", **more) -> None:
        self.feed.append({"day": event["day"], "at": at, "agent": agent, "text": text, "style": style, **more})

    def _read(self, event: dict, at: float) -> None:
        kind, p, day = event["kind"], event["payload"], event["day"]
        if self.now is not None:
            follow(self.now, kind, p, day)
            if kind == "day_closed":
                self.days[day] = json.loads(json.dumps(self.now))
        if kind == "observation_frozen":
            self.first_visit.setdefault((p["agent_id"], p["place_id"]), day)
        elif kind == "action_done":
            self.did[p["agent_id"]][day] = (p["action"]["kind"], p["status"])
            if given := p["changes"].get("given"):
                self.gifts.append({"day": day, "from": p["agent_id"], "to": given["to"], "item": given["item"], "place": p["from_place"]})
            if p["changes"].get("place_id"):
                self.moves[day][p["agent_id"]] = (p["from_place"], p["changes"]["place_id"])
                self.first_visit.setdefault((p["agent_id"], p["changes"]["place_id"]), day)
        if day > 0 and self.first_at is None:
            self.first_at = at
        self.day = max(self.day, day)
        if kind == "decision_made":
            self.outcomes[day][p["outcome"]] += 1
            if p["action"]:
                self.kinds[p["action"]["kind"]] += 1
        elif kind == "attempt_recorded":
            self.costs[day][p["owner_id"]] = p["reserved_ae"] if p["cost_ae"] is None else p["cost_ae"]
        elif kind == "action_done":
            good = p["status"] == "done"
            why = "" if good else f" · {'bentrok' if p['status'] == 'conflict' else 'gagal'}: {REASONS.get(p['reason'], clean(p['reason']))}"
            self._add(event, at, p["agent_id"], action_text(p["action"], p["changes"]) + why, "" if good else "awas",
                      plan=p["action_source"] in ("standing_plan", "continued_plan"))
        elif kind == "agent_day" and p["day_status"] in STATUSES:
            self._add(event, at, p["agent_id"], STATUSES[p["day_status"]], "dim" if p["day_status"] in ("resting", "idle") else "awas")
        elif kind == "tool_worn" and p["holder"] in self.state.get("beings", {}):
            self._add(event, at, p["holder"], f"{NAMES[p['kind']]} miliknya aus", "dim")
        elif kind == "site_done":
            self._add(event, at, next(reversed(p["placed_by"])), f"{BUILDINGS[p['kind']].upper()} di {p['place_id']} JADI, dipasang {pile_text(p['placed_by'])}", "bangun")
        elif kind == "site_gone" and self.state.get("beings"):
            self.nature[day].append(f"{BUILDINGS[p['kind']]} di {p['place_id']} runtuh")
        elif kind == "agent_woke":
            self._add(event, at, p["agent_id"], "bangun", "dim")
        elif kind == "goal_changed":
            text = f": {clean(p['version']['text'])}" if p["op"] in ("create", "revise") else ""
            self._add(event, at, p["agent_id"], GOALS.get(p["op"], clean(p["op"])) + text, "aksen")
        elif kind == "plan_closed" and p["reason"] != "replaced":
            self._add(event, at, p["agent_id"], f"rencana {PLAN_ENDS.get(p['reason'], clean(p['reason']))}", "dim")
        elif kind == "note_changed":
            self.notes[p["agent_id"]].append({"day": day, "text": clean(p["version"]["text"]), "op": p["op"]})
        elif kind == "file_changed":
            said = clean((p.get("line") or {}).get("text") or "")
            if p["op"] == "allocate":
                said, p = ", ".join(f"{clean(b['name'])} {b['limit']}" for b in p["boxes"]), {**p, "file": "AKU.md"}
            elif p["op"] == "guide":
                said, p = clean(p["text"]), {**p, "file": "KELOLA.md"}
            text = f"mencari catatan: {clean(p['text'])}" if p["op"] == "find" else f"{FILE_OPS[p['op']]} {clean(p.get('file') or 'berkasnya')}" + (f": {said}" if said else "")
            self._add(event, at, p["agent_id"], text, "aksen")
        elif kind == "file_refused":
            self._add(event, at, p["agent_id"], f"perubahan berkas ditolak: {REFUSED.get(p['reason'], clean(p['reason']))}", "dim")
        elif kind == "message_tried" and p["said"]["status"] != "done":
            self._add(event, at, p["agent_id"], f"pesannya tidak terkirim: {REASONS.get(p['said']['reason'], REFUSED.get(p['said']['reason'], 'ditolak'))}", "dim")
        elif kind == "goods_asked":
            self.asks.append(p)
        elif kind == "message_sent":
            self.messages[p["message_id"]] = {**p, "text": clean(p["text"]), "at": at, "read": None}
        elif kind == "message_delivered" and p["message_id"] in self.messages:
            self.messages[p["message_id"]]["read"] = day
        elif kind == "mark_left":
            self.marks[p["mark_id"]] = {**p, "text": clean(p["text"]), "gone": None}
        elif kind == "mark_expired" and p["mark_id"] in self.marks:
            self.marks[p["mark_id"]]["gone"] = day
        elif kind in ("regrown", "decayed") and p["qty"]:
            self.nature[day].append(f"{THINGS.get(p['item'], p['item'])} {'tumbuh' if kind == 'regrown' else 'lapuk'} di {p['place_id']}")

    @property
    def beings(self) -> dict[str, dict]:
        return dict(sorted(self.state.get("beings", {}).items()))

    def alerts(self, target: int) -> list[str]:
        found, book = [], self.ledger
        for line in self.log:
            if "PILOT DIHENTIKAN" in line:
                found.append(line.split("UTC", 1)[-1].strip())
        if book.get("stop"):
            found.append(f"pengiriman tertutup: {clean(book['stop'])}")
        if book.get("anomalies"):
            found.append(f"{len(book['anomalies'])} anomali biaya terbuka")
        if self.log and "PERIKSA STOP_AT" in self.log[-1]:
            found.append("jadwal bergeser hampir 30 menit, periksa STOP_AT")
        if self.service in ("inactive", "failed") and self.closed < target:
            found.append(f"layanan {self.service}, dunia tidak berjalan")
        elif self.held and not self.over and self.held not in HOLDS.values():
            found.append(self.held)
        elif self.next_at and not self.held and time.time() - self.next_at > 600 and self.closed < target:
            found.append(f"hari {self.closed + 1} terlambat {int((time.time() - self.next_at) / 60)} menit")
        return found


def morning(state: dict) -> dict:
    """Keadaan sebelum hari pertama, dalam bentuk ringkas yang mudah disalin tiap hari."""
    return {
        "stock": {name: dict(p["stock"]) for name, p in state["places"].items()},
        "waiting": {name: dict(p["waiting"]) for name, p in state["places"].items()},
        "at": {name: b["place_id"] for name, b in state["beings"].items()},
        "bags": {name: dict(b["carrying"]) for name, b in state["beings"].items()},
        "tools": json.loads(json.dumps(state.get("tools", {}))),
        "seen": {name: {k: [v["day"], v["stock"]] for k, v in b.get("places_seen", {}).items()} for name, b in state["beings"].items()},
        "asleep": {name: b["resting_until"] for name, b in state["beings"].items() if b.get("resting_until")}, "sites": json.loads(json.dumps(state.get("sites", {}))),
    }


def follow(now: dict, kind: str, p: dict, day: int) -> None:
    if kind == "drop_released":
        now["waiting"][p["place_id"]][p["item"]] -= p["qty"]
        now["stock"][p["place_id"]][p["item"]] += p["qty"]
    elif kind in ("regrown", "decayed"):
        now["stock"][p["place_id"]][p["item"]] += p["qty"] if kind == "regrown" else -p["qty"]
    elif kind == "tool_worn":
        now["tools"].pop(p["tool_id"], None)
    elif kind == "site_worn":
        now["sites"][p["place_id"]]["placed"][p["item"]] -= 1
    elif kind == "site_done":
        now["sites"][p["place_id"]]["stands_until"] = p["stands_until"]
    elif kind == "site_gone":
        site = now["sites"][p["place_id"]]
        site |= {"placed": dict.fromkeys(site["needs"], 0), "placed_by": {}, "stands_until": None}
    elif kind == "rest_started":
        now["asleep"][p["agent_id"]] = p["wake_day"]
    elif kind == "agent_woke":
        now["asleep"].pop(p["agent_id"], None)
    elif kind == "observation_frozen":
        seen = now["seen"][p["agent_id"]]
        seen |= {k["place_id"]: [k["day"], k["stock"]] for k in p.get("known_places") or []}
        seen[p["place_id"]] = [day, {item: qty for item, qty in p["stock"].items() if qty}]
    elif kind == "action_done":
        who, place, change = p["agent_id"], p["from_place"], p["changes"]
        for pile, name in ((now["bags"][who], "carrying"), (now["stock"][place], "stock"), (now["waiting"][place], "waiting")):
            for item, qty in change[name].items():
                pile[item] += qty
        if built := change.get("built"):
            site = now["sites"][place]
            site["placed"][built["item"]] += 1
            site["placed_by"][who] = site["placed_by"].get(who, 0) + 1
        if (given := change.get("given")) and not change.get("tool"):
            now["bags"][given["to"]][given["item"]] += 1
        if tool := change.get("tool"):
            now["tools"][tool["tool_id"]] = tool
        now["seen"][who] |= {name: [day, stock] for name, stock in (change.get("seen") or {}).items()}
        now["at"][who] = change["place_id"] or place


def service_state() -> str:
    try:
        done = subprocess.run(["systemctl", "is-active", "first-commit-coba"], capture_output=True, text=True, timeout=3)
        state = done.stdout.strip()
        return "jeda" if state != "active" and HELD.exists() else state
    except (OSError, subprocess.SubprocessError):
        return ""


class View:
    def __init__(self, world: World, target: int):
        self.world, self.target = world, target
        self.page, self.scroll, self.pick, self.at_day, self.help = "dunia", 0, 0, None, False
        self.beside: int | None = None
        self.playing, self.eyes, self.since, self.phase = False, False, 0.0, None

    @property
    def shown(self) -> int:
        """Hari yang sedang ditampilkan di peta."""
        return max(0, min(self.at_day or self.world.closed, self.world.closed))

    def tick(self, now: float) -> None:
        """Memajukan pemutaran. phase 0 sampai 1 berarti agent sedang dalam perjalanan hari itu."""
        if not self.playing:
            self.phase = None
            return
        passed = now - self.since
        self.phase = passed / STEP_SECONDS if passed < STEP_SECONDS else None
        if passed >= STEP_SECONDS + HOLD_SECONDS:
            if self.shown >= self.world.closed:
                self.playing, self.at_day = False, None
            else:
                self.at_day, self.since, self.phase = self.shown + 1, now, 0.0

    @property
    def agent(self) -> str | None:
        names = list(self.world.beings)
        return names[self.pick % len(names)] if names else None

    def key(self, name: str) -> bool:
        """False berarti keluar."""
        if name in ("q", "Q", "ctrl-c"):
            return False
        if self.help:
            self.help = False
        elif name in ("?", "h"):
            self.help = True
        elif name in "12345" and name:
            self.page, self.scroll = PAGES[int(name) - 1], 0
        elif name == " " and self.page in ("dunia", "linimasa") and self.world.days:
            self.playing, self.since = not self.playing, time.time()
            if self.playing and self.at_day is None:
                self.at_day = min(self.world.days)
        elif name == "m":
            self.eyes = not self.eyes
        elif name in ("tab", "shift-tab"):
            step = 1 if name == "tab" else -1
            self.page, self.scroll = PAGES[(PAGES.index(self.page) + step) % len(PAGES)], 0
        elif name in ("up", "k", "down", "j"):
            step = -1 if name in ("up", "k") else 1
            if (self.page == "individu" or self.page == "dunia" and self.eyes) and self.world.beings:
                self.pick, self.scroll = (self.pick + step) % len(self.world.beings), 0
            else:
                self.scroll = max(0, self.scroll + step)
        elif name in ("pgup", "pgdn"):
            self.scroll = max(0, self.scroll + (10 if name == "pgdn" else -10))
        elif name in ("home", "g"):
            self.scroll, self.at_day, self.playing = 0, None, False
        elif name in ("left", "right") and self.page in ("dunia", "linimasa"):
            self.playing = False
            now = self.at_day or self.world.day
            self.at_day, self.scroll = min(max(1, now + (1 if name == "right" else -1)), max(1, self.world.day)), 0
            if self.at_day == self.world.day:
                self.at_day = None
        return True

    def frame(self, width: int, height: int) -> list[Line]:
        width, height = max(20, width), max(6, height)
        alerts = self.world.alerts(self.target)
        top = [self._title(width), self._tabs(width), self._progress(width)]
        top += [[(f" ! {text}", "bahaya")] for text in alerts[:3]]
        if self.world.trouble:
            top.append([(f" {self.world.trouble}", "awas")])
        top.append([("─" * width, "dim")])
        room, self.beside = max(1, height - len(top) - 1), None
        if self.help:
            body = self._help()
        elif not self.world.state:
            body = [[("", "")], [("  Menunggu data dunia.", "dim")]]
        else:
            body = getattr(self, f"_page_{self.page}")(width - 2, room)
        if self.beside is None:
            self.scroll = min(self.scroll, max(0, len(body) - room))
            rest, body = len(body) - self.scroll - room, body[self.scroll:]
        else:
            rest = self.beside
        shown = [[(" ", ""), *line] for line in body[:room]]
        shown += [[]] * (room - len(shown))
        return [fit(line, width) for line in [*top, *shown, [*self._keys(width - 1, rest), (" ", "")]]][:height]

    def _title(self, width: int) -> Line:
        world = self.world
        name = f" THE FIRST COMMIT · {clean(world.folder.name)}"
        mark = {"active": ("● berjalan", "baik"), "jeda": ("● dijeda sebentar untuk pilot, lanjut sendiri", "awas"), "": ("○ status tidak diketahui", "dim")}.get(world.service, (f"● {world.service}", "bahaya"))
        if world.closed >= self.target or world.over:
            mark = ("● selesai", "aksen")
        right = f"{clock(time.time())} WIB "
        gap = width - wide(name) - wide(mark[0]) - wide(right) - 3
        if gap < 1:
            return [(name, "bold"), ("  ", ""), mark]
        return [(name, "bold"), ("  ", ""), mark, (" " * (gap + 1), ""), (right, "dim")]

    def _tabs(self, width: int) -> Line:
        short = width < 72
        line: Line = [(" ", "")]
        for n, page in enumerate(PAGES, 1):
            text = f" {n} {SHORT[page] if short else TITLES[page]} "
            line += [(text, "tab" if page == self.page else "dim"), ("" if short else " ", "")]
        return line

    def _progress(self, width: int) -> Line:
        world, room = self.world, max(8, min(40, width - 62))
        part = min(1.0, world.closed / self.target)
        full = int(part * room)
        line: Line = [(f" Hari {world.closed} dari {self.target}  ", "bold"), ("█" * full, "aksen"), ("░" * (room - full), "dim"), (f"  {part:.0%}", "")]
        if world.day > world.closed:
            line.append((f"  ·  hari {world.day} sedang berjalan", "aksen"))
        elif world.held:
            line.append((f"  ·  {world.held}", "aksen" if world.over else "awas"))
        elif world.next_at and world.closed < self.target:
            left = int(world.next_at - time.time())
            text = f"hari {world.closed + 1} dibuka {left // 60}:{left % 60:02d} lagi" if left > 0 else f"hari {world.closed + 1} segera dibuka"
            line.append((f"  ·  {text}", ""))
        return line

    def _keys(self, width: int, rest: int) -> Line:
        play = "spasi berhenti" if self.playing else "spasi putar ulang"
        extra = {
            "dunia": f"{play} · ←→ hari · m {'semua' if self.eyes else 'mata agent'}{' · ↑↓ ganti agent' if self.eyes else ''}",
            "individu": "↑↓ pilih individu · PgUp PgDn gulir", "linimasa": f"←→ ganti hari · {play} · ↑↓ gulir",
        }.get(self.page, "↑↓ gulir")
        text = f" 1-5 halaman · {extra} · ? bantuan · q keluar"
        more = f"↓ {rest} baris lagi " if rest > 0 else ""
        text = cut(text, max(0, width - wide(more) - 1))
        return [(text, "dim"), (" " * max(1, width - wide(text) - wide(more)), ""), (more, "aksen")]

    def _help(self) -> list[Line]:
        rows = [
            ("1 sampai 5", "buka halaman langsung"), ("Tab", "halaman berikutnya"), ("↑ ↓", "gulir, atau pilih individu di halaman Individu"),
            ("PgUp PgDn", "gulir sepuluh baris"), ("← →", "hari sebelumnya atau berikutnya di Dunia dan Linimasa"),
            ("spasi", "putar ulang dari hari 1, atau berhenti"), ("m", "melihat peta lewat ingatan satu agent, ↑ ↓ mengganti agent"),
            ("Home", "kembali ke paling atas dan ke hari terbaru"), ("q", "keluar"),
        ]
        lines: list[Line] = [[("Bantuan", "bold")], []]
        lines += [[(pad(key, 14), "aksen"), (text, "")] for key, text in rows]
        lines += [[], [("Tampilan ini hanya membaca. Menutupnya tidak memengaruhi dunia.", "dim")],
                  [("Peta menunjukkan keadaan pada akhir hari yang dipilih. Jalur terang dilewati pada hari itu.", "dim")],
                  [("Huruf di belakang nomor agent: K keranjang, R rakit, N kendi, P perkakas.", "dim")],
                  [("▸ berarti tindakan dari rencana lama, tanpa bertanya lagi ke model.", "dim")],
                  [("Alasan batin individu tidak direkam. Yang terlihat hanya pilihan dan akibatnya.", "dim")]]
        return lines

    # Dunia

    def _here(self, place: str) -> list[Line]:
        found = []
        for name, being in self.world.beings.items():
            if being["place_id"] == place:
                asleep, plan = being.get("resting_until"), being.get("plan")
                found.append([(name, "bold"), ("  tidur" if asleep else "  rencana" if plan else "", "dim")])
        return found

    def _page_dunia(self, width: int, room: int) -> list[Line]:
        places = self.world.state["places"]
        lines: list[Line] = []
        if set(places) == set(SPOTS) and self.world.days and width >= MAP_WIDTH:
            return self._map(width, room)
        if len(places) > 5 or "wood" in next(iter(places.values()))["stock"]:
            if not self.world.days:
                return [[("Keadaan harian belum terbaca.", "dim")]]
            day = max(self.shown, min(self.world.days))
            now = self.world.days[day]
            lines.append([(f"Hari {day}", "bold"), ("  ▶ memutar ulang" if self.playing else "", "aksen")])
            for name in places:
                ground = "".join(LETTERS[t["kind"]] for t in now["tools"].values() if t["holder"] == name)
                line: Line = [(f"{name:<5} ", "bold"), *fit(pips(now["stock"][name], 0, 16), 16), (f" {ground:<3}", "jejak")]
                for who, at in now["at"].items():
                    if at == name:
                        tool = next((LETTERS[t["kind"]] for t in now["tools"].values() if t["holder"] == who), " ")
                        line += [(who[1:], token_style(who)), (tool, "jejak")]
                lines.append(line)
            lines += [[], *self._feed([r for r in self.world.feed if r["day"] == day], width)]
            return lines
        elif width >= 98:
            box = (width - 4) // len(places)
            columns = []
            for name, place in places.items():
                inner = box - 4
                rows: list[Line] = [[("┌─ ", "dim"), (name, "bold"), (" " + "─" * (box - wide(name) - 6) + "┐ ", "dim")]]
                body = [self._stock(place, thing, inner) for thing in place["stock"]] + [[("─" * (inner - 1), "dim")]] + (self._here(name) or [[("kosong", "dim")]])
                rows += [[("│ ", "dim"), *fit(b, inner - 1), (" │ ", "dim")] for b in body]
                columns.append(rows)
            tall = max(map(len, columns))
            for n, rows in enumerate(columns):
                rows += [[("│ ", "dim"), (" " * (box - 5), ""), (" │ ", "dim")]] * (tall - len(rows))
                rows.append([("└" + "─" * (box - 3) + "┘ ", "dim")])
            for parts in zip(*columns, strict=True):
                lines.append([piece for part in parts for piece in fit(part, box)])
            lines.append([("Cincin: l0, l1, l2, l3, l4, lalu kembali ke l0. Keadaan akhir hari ", "dim"), (str(self.world.closed), "dim")])
        else:
            for name, place in places.items():
                line: Line = [(f"{name}  ", "bold")]
                for thing in place["stock"]:
                    label = THINGS[thing]
                    line += [(f"{label} {place['stock'][thing]}/{place['capacity'][thing]}  ", thing)]
                line.append((" ".join(row[0][0] for row in self._here(name)) or "kosong", ""))
                lines.append(line)
        lines += [[], [("Kejadian terbaru", "bold")]]
        return lines + self._feed(reversed(self.world.feed[-400:]), width)

    def _map(self, width: int, room: int) -> list[Line]:
        world, day = self.world, max(self.shown, min(self.world.days))
        now, before = world.days[day], world.days.get(day - 1)
        tall, space = next(((h, s) for h, s in ((6, 2), (6, 1), (5, 1)) if 4 * h + 3 * s + 5 <= room), (4, 1))
        gap = 5 if width >= 117 else 3 if width >= 99 else 2
        wide_box = (width - 5 * gap) // 6
        board = Canvas(6 * wide_box + 5 * gap, 4 * tall + 3 * space)
        moves = world.moves.get(day, {})
        used = {frozenset(pair) for pair in moves.values()}
        eyes = self.agent if self.eyes else None
        known = now["seen"].get(eyes, {}) if eyes else None

        def corner(name: str) -> tuple[int, int]:
            return SPOTS[name][0] * (wide_box + gap), SPOTS[name][1] * (tall + space)

        def track(a: str, b: str) -> list[tuple[int, int]]:
            (ax, ay), (bx, by) = corner(a), corner(b)
            if ay == by:
                cells = [(x, ay + tall // 2) for x in range(min(ax, bx) + wide_box, max(ax, bx))]
                return cells if ax < bx else cells[::-1]
            cells = [(ax + wide_box // 2, y) for y in range(min(ay, by) + tall, max(ay, by))]
            return cells if ay < by else cells[::-1]

        for a, b, kind in ROADS:
            flat, upright, style = STROKES[kind]
            walked = frozenset((a, b)) in used and not eyes
            for x, y in track(a, b):
                board.put(x, y, flat if corner(a)[1] == corner(b)[1] else upright, "jejak" if walked else style if not eyes or {a, b} <= set(known) else "dim")

        walking = {} if self.phase is None or before is None else moves
        here = {name: [who for who, place in now["at"].items() if place == name and who not in walking] for name in SPOTS}
        for name in SPOTS:
            (x, y), inner = corner(name), wide_box - 2
            fog = known is not None and name not in known
            memory = known[name] if known is not None and not fog else None
            busy = bool(here[name]) if known is None else now["at"].get(eyes) == name
            edge = "dim" if fog else "aksen" if busy else "jalan"
            board.put(x, y, "╭" + "─" * inner + "╮", edge)
            for row in range(1, tall - 1):
                board.put(x, y + row, "│" + " " * inner + "│", edge)
            board.put(x, y + tall - 1, "╰" + "─" * inner + "╯", edge)
            board.put(x + 2, y, f" {name if not fog else '?'} ", "dim" if fog else "bold")
            if fog:
                board.put(x + 1, y + tall // 2, "tak dikenal"[:inner], "dim")
                continue
            stock = memory[1] if memory else now["stock"][name]
            if memory and now["at"].get(eyes) != name:
                board.put(x + wide_box - 6, y, f" H{memory[0]} "[:5], "dim")
            at = x + 1
            for text, style in pips(stock, 0, inner):
                at = board.put(at, y + 1, text, style)
            row = y + 2
            if tall >= 6:
                counts: Line = [(f"{INITIALS[thing]}{qty} ", thing) for thing, qty in stock.items() if qty]
                at = x + 1
                for text, style in fit(counts, inner) if size_of(counts) > inner + 1 else counts:
                    at = board.put(at, row, text.rstrip() if at + len(text) > x + inner else text, style)
                row += 1
            ground = "".join(LETTERS[t["kind"]] for t in now["tools"].values() if t["holder"] == name)
            if (site := now.get("sites", {}).get(name)) and not memory:
                have, need = sum(site["placed"].values()), sum(site["needs"].values())
                label = f"{BUILDINGS[site['kind']]} " + (f"s.d. H{site['stands_until']}" if site["stands_until"] else f"{have}/{need}")
                board.put(x + 2, y + tall - 1, f" {label} "[: inner - 1], "bangun" if site["stands_until"] or have else "dim")
            given = [g for g in world.gifts if g["day"] == day and g["place"] == name]
            if given and not memory:
                text = " ".join(f"{g['from'][1:]}→{g['to'][1:]}" for g in given)
                row_at = y if name in now.get("sites", {}) else y + tall - 1
                board.put(x + max(2, wide_box - 3 - len(text)), row_at, f" {cut(text, inner - 3)} ", "hadiah")
            if ground and not memory:
                board.put(x + 2, y + tall - 1, f" {ground} ", "jejak")
            people = here[name] if known is None else [w for w in here[name] if w == eyes or now["at"].get(eyes) == name]
            per, rows = inner // 3, y + tall - 1 - row
            most = per * rows
            for n, who in enumerate(people if len(people) <= most else people[: most - 1]):
                self._token(board, x + 1 + 3 * (n % per), row + n // per, who, now)
            if len(people) > most:
                board.put(x + 1 + 3 * (per - 1), row + rows - 1, f"+{len(people) - most + 1}", "bold")

        for who, (a, b) in walking.items():
            if eyes and who != eyes:
                continue
            path = track(a, b)
            mates = sorted(w for w, pair in walking.items() if frozenset(pair) == frozenset((a, b)))
            x, y = path[min(len(path) - 1, int(self.phase * len(path)))]
            level = corner(a)[1] == corner(b)[1]
            shift = mates.index(who) - (len(mates) - 1) // 2
            self._token(board, x - 1 + (0 if level else 3 * shift), y + (shift if level else 0), who, now)

        self._legend(board, corner("miru")[0], corner("tavi")[1], corner("selo")[0] - gap - corner("miru")[0], tall + space - 1)
        shown = "" if day == world.closed else f" dari {world.closed}"
        head: Line = [(f"Hari {day}{shown}", "bold")]
        if world.joined:
            head.append((f"  ·  aturan baru sejak hari {world.joined + 1}", "bangun" if day > world.joined else "dim"))
        if self.playing:
            head.append(("  ▶ memutar ulang", "aksen"))
        if eyes:
            head += [("  ·  ingatan ", "dim"), (f" {eyes[1:]} ", token_style(eyes)), (f" mengenal {len(known)} dari {len(SPOTS)} lokasi", "dim")]
        else:
            head.append((f"  ·  {len(moves)} agent pindah, {sum(1 for w in world.did if world.did[w].get(day, ('', ''))[0] == 'observe')} mengamati", "dim"))
        rows = [r for r in world.feed if r["day"] == day and (not eyes or r["agent"] == eyes)]
        return [head, *board.lines(), [], *self._feed(rows, width)]

    def _token(self, board: Canvas, x: int, y: int, who: str, now: dict) -> None:
        tool = next((LETTERS[t["kind"]] for t in now["tools"].values() if t["holder"] == who), "z" if who in now["asleep"] else " ")
        board.put(board.put(x, y, who[1:], token_style(who)), y, tool, "jejak" if tool != "z" else "dim")

    def _legend(self, board: Canvas, x: int, y: int, width: int, height: int) -> None:
        rows: list[Line] = [
            [piece for k, label in list(THINGS.items())[:3] for piece in (("■", k), (f" {INITIALS[k]} {label}  ", "dim"))],
            [piece for k, label in list(THINGS.items())[3:] for piece in (("■", k), (f" {INITIALS[k]} {label}  ", "dim"))],
            [("K", "jejak"), (" keranjang  ", "dim"), ("R", "jejak"), (" rakit", "dim")],
            [("P", "jejak"), (" perkakas   ", "dim"), ("N", "jejak"), (" kendi", "dim")],
            [("╌╌", "awas"), (" kering  ", "dim"), ("≈≈", "water"), (" air  ", "dim"), ("──", "jejak"), (" dilewati", "dim")],
        ]
        for n, line in enumerate(rows[:height]):
            at = x + 1
            for text, style in fit(line, width - 1):
                at = board.put(at, y + n, text, style)

    def _stock(self, place: dict, thing: str, width: int) -> Line:
        have, most = place["stock"][thing], place["capacity"][thing]
        label = f"{THINGS[thing]:<6}"
        text = f" {have}/{most}"
        room = min(most, max(1, width - wide(label) - wide(text) - 1))
        full = round(have / most * room) if most else 0
        return [(label, ""), ("■" * full, thing), ("·" * (room - full), "dim"), (text, "")]

    def _feed(self, rows, width: int) -> list[Line]:
        lines, last = [], None
        for row in rows:
            head = f"H{row['day']:<3}" if row["day"] != last else "    "
            last = row["day"]
            first = [(head + " ", "dim"), (f"{row['agent']} ", "bold"), ("▸ " if row.get("plan") else "  ", "dim")]
            lines += wrap(row["text"], width, first, row["style"])
        return lines or [[("Belum ada kejadian.", "dim")]]

    # Individu

    def _page_individu(self, width: int, room: int) -> list[Line]:
        table: list[Line] = [[("      lokasi  bawaan   alat   energi  rencana", "dim")]]
        for n, (name, b) in enumerate(self.world.beings.items()):
            plan, mine, chosen = b.get("plan"), self._tools(name), n == self.pick % len(self.world.beings)
            limit = 7 if any(t["kind"] == "basket" for t in mine) else 4
            held = "".join(f"{LETTERS[t['kind']]}{max(0, t['last_day'] - self.world.closed)}" for t in mine)
            row: Line = [("› " if chosen else "  ", "aksen"), (f" {name[1:]} ", token_style(name)), (f" {b['place_id']:<6}", "pilih" if chosen else "")]
            row += [("  ", ""), *fit(pips(b["carrying"], max(0, limit - len(mine)), 7), 7), ("  ", ""), (f"{held:<6}", "jejak"), (f"{b['energy_ae']:>6}  ", "dim")]
            if b.get("resting_until"):
                row.append((f"tidur s.d. H{b['resting_until']}", "dim"))
            elif plan:
                row += [("▰" * plan["position"], "aksen"), ("▱" * (len(plan["steps"]) - plan["position"]), "dim")]
            table.append(row)
        table.append([("  alat: huruf dan sisa harinya", "dim")])
        if width < 100:
            return [*table, [], *self._detail(width)]
        left, blank = 50, [[]] * room
        detail = self._detail(width - left - 2)
        self.scroll = min(self.scroll, max(0, len(detail) - room))
        self.beside = len(detail) - self.scroll - room
        pairs = zip((table + blank)[:room], (detail[self.scroll:] + blank)[:room], strict=True)
        return [[*fit(a, left), ("│ ", "dim"), *d] for a, d in pairs]

    def _tools(self, holder: str) -> list[dict]:
        return [t for t in self.world.state.get("tools", {}).values() if t["holder"] == holder]

    def _detail(self, width: int) -> list[Line]:
        name, world = self.agent, self.world
        if not name:
            return []
        b = world.beings[name]
        lines: list[Line] = [[(name, "bold"), (f"  di {b['place_id']}, energi {b['energy_ae']} Æ", "dim")]]
        lines.append([("  membawa ", "dim"), (pile_text(b["carrying"]), "")])
        if tools := self._tools(name):
            lines += wrap(", ".join(f"{NAMES[t['kind']]} sampai hari {t['last_day']}" for t in tools), width, [("  alat ", "dim")])
        if seen := b.get("places_seen"):
            lines += wrap(", ".join(f"{k} (hari {v['day']})" for k, v in seen.items()), width, [("  tahu ", "dim")])
        if tried := b.get("tried"):
            lines += wrap(", ".join(f"{' + '.join(NAMES.get(i, clean(i)) for i in k.split('+'))} = {NAMES.get(v, 'tidak ada')}" for k, v in tried.items()), width, [("  coba ", "dim")])
        lines += [[], [("Tujuan", "aksen")]]
        goals = [(g["versions"][-1]) for g in b["goals"].values()]
        for v in goals:
            lines += wrap(v["text"], width, [("  ", "")], "" if v["status"] == "active" else "dim")
        lines += [] if goals else [[("  Belum pernah membuat tujuan.", "dim")]]
        lines += [[], [("Rencana", "aksen")]]
        plan = b.get("plan")
        if plan:
            for n, step in enumerate(plan["steps"]):
                mark = "✓" if n < plan["position"] else "›" if n == plan["position"] else " "
                lines.append([(f"  {mark} hari {plan['start_day'] + n}: {action_text(step)}", "dim" if n < plan["position"] else "")])
        else:
            lines.append([("  Tidak sedang menjalankan rencana.", "dim")])
        lines += [[], [("Catatan terakhir", "aksen")]]
        for note in reversed(world.notes[name][-3:]):
            lines += wrap(note["text"], width, [(f"  H{note['day']:<3} ", "dim")])
        lines += [] if world.notes[name] else [[("  Belum ada catatan.", "dim")]]
        if "desk" in b:
            lines += [[], [("Berkas pribadi", "aksen")]]
            limits = {box["name"]: f" dari {box['limit']}, bila penuh {box['when_full'].replace('_', ' ')}" for box in b["desk"].get("boxes") or []}
            if b["desk"].get("guide") is not None:
                since = b["desk"].get("guide_changed")
                lines += [[("  KELOLA.md", "bold"), (f"  diubah hari {since}" if since else "  isi awal", "dim")]]
                lines += wrap(clean(b["desk"]["guide"]), width, [("    ", "dim")]) if b["desk"]["guide"] else [[("    kosong", "dim")]]
            for title, file in sorted(b["desk"]["files"].items(), key=lambda row: (row[0] != "AKU.md", row[0])):
                lines.append([(f"  {clean(title)}", "bold"), (f"  {sum(len(row['text']) for row in file['lines'])} karakter{limits.get(title, '')}, diubah hari {file['changed']}", "dim")])
                for row in file["lines"]:
                    lines += wrap(row["text"], width, [(f"    H{row['day']:<3} ", "dim")])
            lines += [] if b["desk"]["files"] else [[("  Semua berkasnya kosong.", "dim")]]
        talk = [m for m in world.messages.values() if name in (m["sender"], m["recipient"])]
        lines += [[], [("Pesan", "aksen")]]
        for m in reversed(talk[-4:]):
            way = f"ke {m['recipient']}" if m["sender"] == name else f"dari {m['sender']}"
            lines += wrap(m["text"], width, [(f"  H{m['day']:<3} ", "dim"), (f"{way}: ", "bold")])
        lines += [] if talk else [[("  Belum pernah berkirim pesan.", "dim")]]
        lines += [[], [("Riwayat", "aksen")]]
        return lines + self._feed([r for r in reversed(world.feed) if r["agent"] == name], width)

    # Percakapan

    def _page_percakapan(self, width: int, room: int) -> list[Line]:
        world = self.world
        pairs = Counter(tuple(sorted((m["sender"], m["recipient"]))) for m in world.messages.values())
        lines: list[Line] = []
        if world.gifts or world.asks:
            lines += [[(f"{len(world.gifts)} pemberian, {len(world.asks)} permintaan", "bold")]]
            both = [(g["day"], g["from"], "→", g["to"], f"memberi {NAMES.get(g['item'], clean(g['item']))}", "hadiah") for g in world.gifts]
            both += [(a["day"], a["sender"], "?", a["recipient"], f"meminta {NAMES.get(a['item'], clean(a['item']))}", "dim") for a in world.asks]
            for on, a, way, b, text, style in sorted(both, key=lambda row: -row[0])[:12]:
                lines.append([(f"H{on:<3} ", "dim"), (f" {a[1:]} ", token_style(a)), (f" {way} ", style), (f" {b[1:]} ", token_style(b)), (f"  {text}", style)])
            lines.append([])
        for name, site in world.state.get("sites", {}).items():
            still = {k: n - site["placed"][k] for k, n in site["needs"].items() if n > site["placed"][k]}
            fate = f"berdiri sampai hari {site['stands_until']}" if site["stands_until"] else f"masih kurang {pile_text(still)}"
            lines += wrap(f"{fate}. Pemasang: {pile_text(site['placed_by'])}", width, [(f"{BUILDINGS[site['kind']]} di {name}: ", "bangun")])
        lines += [[]] if world.state.get("sites") else []
        lines += [[(f"{len(world.messages)} pesan, {len(pairs)} pasangan", "bold")]]
        if pairs:
            lines += wrap(", ".join(f"{a} dan {b} ({n})" for (a, b), n in pairs.most_common(12)), width, [("", "")], "dim")
        lines.append([])
        for m in reversed(world.messages.values()):
            fate = f"diterima hari {m['read']}" if m["read"] else "belum diterima"
            lines.append([(f"H{m['day']:<3} ", "dim"), (m["sender"], "bold"), (" ke ", "dim"), (m["recipient"], "bold"), (f"  {fate}", "dim")])
            lines += [*wrap(m["text"], width, [("     ", "")]), []]
        if not world.messages:
            lines += [[("Belum ada pesan.", "dim")], []]
        lines.append([(f"Tanda di lokasi ({len(world.marks)})", "bold")])
        for m in reversed(world.marks.values()):
            gone = f", hilang hari {m['gone']}" if m["gone"] else ""
            lines += wrap(m["text"], width, [(f"H{m['day']:<3} ", "dim"), (m["author"], "bold"), (f" di {m['place_id']}{gone}: ", "dim")])
        return lines if world.marks else [*lines, [("Belum ada tanda.", "dim")]]

    # Linimasa

    def _page_linimasa(self, width: int, room: int) -> list[Line]:
        world = self.world
        day = self.at_day or max(1, world.day)
        rows = [r for r in world.feed if r["day"] == day]
        band = self._band(width, day)
        costs, results = world.costs[day], world.outcomes[day]
        at = f", mulai {when(rows[0]['at'])} WIB" if rows else ""
        lines: list[Line] = [
            *band,
            [("← ", "aksen"), (f"Hari {day}", "bold"), (" →", "aksen"), (at, "dim")],
            [(f"{sum(results.values())} kesempatan, {results['ok']} jawaban sah, biaya {sum(costs.values())} Æ", "dim")], [],
        ]
        notes = {name: [n for n in found if n["day"] == day] for name, found in world.notes.items()}
        for name in dict.fromkeys(r["agent"] for r in rows):
            for n, row in enumerate(r for r in rows if r["agent"] == name):
                first = [(f"{name if n == 0 else '':<4} ", "bold"), ("▸ " if row.get("plan") else "  ", "dim")]
                lines += wrap(row["text"], width, first, row["style"])
            for note in notes.get(name, []):
                lines += wrap(note["text"], width, [("       catatan: ", "dim")], "dim")
        if world.nature[day]:
            lines += [[], *wrap(", ".join(world.nature[day]), width, [("Alam  ", "bold")], "dim")]
        return lines if rows else [*lines, [("Belum ada kejadian pada hari ini.", "dim")]]

    def _band(self, width: int, day: int) -> list[Line]:
        """Satu baris per agent, satu huruf per hari."""
        world, room = self.world, max(10, width - 6)
        last = max(world.day, 1)
        first = max(1, min(day - room // 2, last - room + 1))
        days = range(first, min(last, first + room - 1) + 1)
        lines: list[Line] = [[("Kegiatan  ", "bold"), *(piece for k, label in MARK_NAMES.items() for piece in ((MARKS[k][0], MARKS[k][1]), (f" {label}  ", "dim")))]]
        skip = (11 - first % 10) % 10 or 10
        ruler = f"{first:<{skip}}" + "".join(f"{d:<10}" for d in range(first + skip, days[-1] + 1, 10))
        lines.append([("      ", ""), (cut(ruler, room), "dim")])
        for name in world.beings:
            row: Line = [(f" {name[1:]} ", token_style(name)), ("  ", "")]
            for d in days:
                kind, status = world.did[name].get(d, ("", ""))
                mark, style = MARKS.get(kind, ("+" if kind else " ", ""))
                style = "bahaya" if status in ("failed", "conflict") else style
                row.append((mark, "pilih" if d == day else style))
            lines.append(row)
        return [*lines, []]

    # Angka

    def _explored(self, width: int) -> list[Line]:
        world, whole = self.world, len(self.world.state["places"])
        lines: list[Line] = [[("Lokasi yang sudah didatangi", "aksen")]]
        for name in world.beings:
            days = sorted(d for (who, _), d in world.first_visit.items() if who == name)
            lines.append([("  ", ""), (f" {name[1:]} ", token_style(name)), ("  ", ""), ("■" * len(days), "baik"), ("·" * (whole - len(days)), "dim"),
                          (f"  {len(days)}/{whole}", ""), (f"  terakhir hari {days[-1]}" if days else "", "dim")])
        return [*lines, []]

    def _page_angka(self, width: int, room: int) -> list[Line]:
        world, book = self.world, self.world.ledger
        lines: list[Line] = [*self._explored(width), [("Biaya", "aksen")]]
        if book:
            spent = book["final"] + book["held"]
            lines.append([(f"  {spent} Æ (${spent / 1_000_000:.4f})", "bold"), (f" dari {book['bills']} permintaan", "")])
            lines.append([(f"  rata-rata {book['final'] / book['bills']:.0f} Æ per permintaan" if book["bills"] else "  belum ada permintaan", "dim")])
            lines.append([(f"  belum jelas {book['unclear']}, anomali terbuka {len(book['anomalies'])}", "awas" if book["unclear"] or book["anomalies"] else "dim")])
        else:
            lines.append([("  Ledger belum ada.", "dim")])
        days = [sum(world.costs[d].values()) for d in range(1, world.closed + 1)][-max(10, width - 24):]
        if days:
            top = max(max(days), 1)
            lines.append([("  per hari ", "dim"), ("".join("▁▂▃▄▅▆▇█"[min(7, int(d / top * 7.99))] for d in days), "aksen"), (f" {days[-1]} Æ", "")])
        total = sum(world.outcomes.values(), Counter())
        answered = sum(total[k] for k in ("ok", "invalid", "refused", "filtered"))
        chances, silent = sum(total.values()), sum(total.values()) - answered - total["budget_denied"]
        lines += [[], [("Jawaban sampai sekarang", "aksen")]]
        for label, part, whole, good, limit in (
            ("jawaban sah", total["ok"], answered, lambda r: r >= 90, "minimal 90%"),
            ("tertunda jatah", total["budget_denied"], chances, lambda r: r <= 5, "maksimal 5%"),
            ("tanpa jawaban", silent, chances, lambda r: r <= 5, "maksimal 5%"),
        ):
            rate = 100 * part / whole if whole else None
            style = "dim" if rate is None else "baik" if good(rate) else "awas"
            lines.append([(f"  {label:<16}", ""), (f"{part}/{whole}" + (f" = {rate:.1f}%" if rate is not None else ", belum ada data"), style), (f"  {limit}", "dim")])
        lines += [[], [("Pilihan tindakan", "aksen")]]
        names = {"take": "mengambil", "drop": "menaruh", "move": "pindah", "say": "berkata", "leave_mark": "memberi tanda", "set_plan": "menyusun rencana",
                 "cancel_plan": "membatalkan rencana", "observe": "mengamati", "rest": "tidur", "no_op": "diam", "combine": "menggabungkan", "continue_plan": "melanjutkan rencana",
                 "give": "memberi", "ask": "meminta", "build": "membangun"}
        most = max(world.kinds.values(), default=1)
        for kind, n in world.kinds.most_common():
            lines.append([(f"  {names.get(kind, clean(kind)):<20}", ""), ("■" * max(1, round(n / most * min(30, max(5, width - 32)))), "aksen"), (f" {n}", "")])
        if self.world.notes_fd is not None:
            lines += [[], [("Latihan gangguan", "aksen")]]
            for number, label, day in DRILLS:
                done = next((line for line in reversed(world.log) if f"latihan {number} LULUS" in line or f"latihan {number} GAGAL" in line), None)
                state = ("menunggu", "dim") if done is None else ("lulus", "baik") if "LULUS" in done else ("GAGAL", "bahaya")
                lines.append([(f"  {number}. {label:<28}", ""), state, ("" if done else f", sekitar hari {day}", "dim")])
            lines += [[], [("Catatan pengawas", "aksen")]]
            for line in reversed(world.log[-12:]):
                stamp, _, text = line.partition(" UTC  ")
                at = when(datetime.strptime(stamp, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc).timestamp()) if text else ""
                lines += wrap(text or line, width, [(f"  {at} ", "dim")])
        return lines


def interactive(screen, view: View) -> None:
    import curses

    curses.curs_set(0)
    styles = {"": 0, "bold": curses.A_BOLD, "dim": curses.A_DIM, "tab": curses.A_REVERSE | curses.A_BOLD, "pilih": curses.A_REVERSE}
    pairs = {"aksen": curses.COLOR_CYAN, "water": curses.COLOR_BLUE, "fiber": curses.COLOR_GREEN, "baik": curses.COLOR_GREEN,
             "awas": curses.COLOR_YELLOW, "bahaya": curses.COLOR_RED, "wood": curses.COLOR_YELLOW, "clay": curses.COLOR_RED,
             "stone": curses.COLOR_WHITE, "jejak": curses.COLOR_YELLOW, "gerak": curses.COLOR_CYAN, "ucap": curses.COLOR_MAGENTA, "hadiah": curses.COLOR_MAGENTA, "bangun": curses.COLOR_YELLOW, "jalan": curses.COLOR_WHITE}
    faces = {f"g{n}": (curses.COLOR_BLACK, c) for n, c in enumerate((curses.COLOR_CYAN, curses.COLOR_GREEN, curses.COLOR_YELLOW, curses.COLOR_MAGENTA,
             curses.COLOR_WHITE, curses.COLOR_CYAN, curses.COLOR_GREEN, curses.COLOR_YELLOW, curses.COLOR_MAGENTA, curses.COLOR_WHITE))}
    if curses.has_colors():
        curses.use_default_colors()
        if curses.COLORS >= 256:
            pairs, faces = COLORS, {name: (16, color) for name, color in FACES.items()}
        for n, (name, color) in enumerate(pairs.items(), 1):
            curses.init_pair(n, color, -1)
            styles[name] = curses.color_pair(n) | (curses.A_BOLD if name in ("bahaya", "jejak") else 0)
        for n, (name, (ink, paper)) in enumerate(faces.items(), len(pairs) + 1):
            curses.init_pair(n, ink, paper)
            styles[name] = curses.color_pair(n) | curses.A_BOLD
    keys = {curses.KEY_UP: "up", curses.KEY_DOWN: "down", curses.KEY_LEFT: "left", curses.KEY_RIGHT: "right", curses.KEY_PPAGE: "pgup",
            curses.KEY_NPAGE: "pgdn", curses.KEY_HOME: "home", curses.KEY_BTAB: "shift-tab", 9: "tab", 3: "ctrl-c"}
    read = 0.0
    while True:
        screen.timeout(100 if view.playing else 1000)
        view.tick(time.time())
        if time.time() - read >= 3:
            view.world.refresh()
            read = time.time()
        height, width = screen.getmaxyx()
        screen.erase()
        for y, line in enumerate(view.frame(width, height)[:height]):
            x = 0
            for text, style in line:
                text = cut(text, width - x - (1 if y == height - 1 else 0))
                try:
                    screen.addstr(y, x, text, styles.get(style, 0))
                except curses.error:
                    break
                x += wide(text)
        screen.refresh()
        code = screen.getch()
        if code == -1 or code == curses.KEY_RESIZE:
            continue
        if not view.key(keys.get(code, chr(code) if 32 <= code < 127 else "")):
            return


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Amati satu dunia natural di terminal. Hanya membaca.")
    parser.add_argument("world", type=Path)
    parser.add_argument("ledger", type=Path)
    parser.add_argument("--target", type=int, default=72, help="hari terakhir yang dinilai")
    parser.add_argument("--catatan-fd", type=int, help="berkas catatan pengawas yang sudah dibuka")
    parser.add_argument("--sebelum", type=Path, help="world.sqlite dunia induk, bila dunia ini lanjutannya")
    parser.add_argument("--cetak", choices=PAGES, help="cetak satu halaman sebagai teks lalu selesai")
    parser.add_argument("--ukuran", default="120x40", help="lebar x tinggi untuk --cetak")
    parser.add_argument("--hari", type=int, help="hari yang ditampilkan oleh --cetak")
    args = parser.parse_args(argv)
    view = View(World(args.world, args.ledger, args.catatan_fd, args.sebelum), args.target)
    if args.cetak:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8")
        view.page, view.at_day = args.cetak, args.hari
        view.world.refresh()
        width, height = map(int, args.ukuran.split("x"))
        print("\n".join("".join(text for text, _ in line).rstrip() for line in view.frame(width, height)))
        return 0
    if not sys.stdout.isatty():
        print("Butuh terminal. Dari laptop: ssh -t vps tfc-coba pantau", file=sys.stderr)
        return 1
    import curses

    locale.setlocale(locale.LC_ALL, "")
    os.environ.setdefault("ESCDELAY", "25")
    try:
        curses.wrapper(interactive, view)
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
