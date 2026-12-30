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

PAGES = ("dunia", "individu", "percakapan", "linimasa", "pilot")
TITLES = {"dunia": "Dunia", "individu": "Individu", "percakapan": "Percakapan", "linimasa": "Linimasa", "pilot": "Pilot"}
SHORT = {"dunia": "Dunia", "individu": "Orang", "percakapan": "Pesan", "linimasa": "Hari", "pilot": "Pilot"}
THINGS = {"water": "air", "fiber": "serat", "wood": "kayu", "clay": "tanah liat", "stone": "batu"}
TOOLS = {"basket": "keranjang", "raft": "rakit", "jar": "kendi", "tool": "perkakas"}
NAMES = THINGS | TOOLS
REASONS = {
    "bawaan_penuh": "bawaan penuh", "lokasi_penuh": "lokasi penuh", "stok_kosong": "stok kosong", "keduluan": "keduluan yang lain",
    "butuh_satu_water": "butuh satu air", "butuh_satu_fiber": "butuh satu serat", "tidak_punya_barang": "tidak punya barangnya",
    "penerima_tidak_hadir": "penerima tidak hadir", "bukan_tetangga": "bukan lokasi tetangga", "terhalang_air": "terhalang air",
    "tidak_menghasilkan": "tidak menghasilkan apa-apa",
}
STATUSES = {
    "deferred": "tertunda, jatah energi kurang", "interrupted": "gangguan provider", "blocked": "permintaan ditutup",
    "invalid": "jawaban tidak sah", "resting": "tidur", "idle": "tidak ada tindakan",
}
PLAN_ENDS = {"replaced": "diganti", "cancelled": "dibatalkan", "plan_finished": "selesai", "plan_failed": "gagal"}
GOALS = {"create": "membuat tujuan", "revise": "mengubah tujuan", "pause": "menunda tujuan", "resume": "melanjutkan tujuan",
         "complete": "menyelesaikan tujuan", "abandon": "meninggalkan tujuan"}
DRILLS = (("1", "Restart layanan", 3), ("2", "SIGKILL saat hari dibuka", 10), ("3", "Backup dan pemulihan", 20), ("4", "Ledger hilang", 20),
          ("5", "Reboot server", 30), ("6", "Tutup dan buka pengiriman", 40), ("7", "Jeda", 50), ("8", "Backup malam", 56))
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


def action_text(action: dict, changes: dict | None = None) -> str:
    kind, changes = action.get("kind"), changes or {}
    thing = NAMES.get(action.get("item"), clean(action.get("item")))
    if kind == "take":
        qty = (changes.get("carrying") or {}).get(action["item"], 1)
        return f"mengambil {f'{qty} ' if qty > 1 else ''}{thing}"
    if kind == "combine":
        made = (changes.get("tool") or {}).get("kind")
        return f"menggabungkan {' + '.join(NAMES.get(i, clean(i)) for i in action['items'])}" + (f" menjadi {NAMES[made].upper()}" if made else "")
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

    def __init__(self, folder: Path, ledger: Path, notes_fd: int | None = None):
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
        self.ledger: dict = {}
        self.log: list[str] = []
        self.next_at, self.service, self.service_at, self.trouble = None, "", 0.0, ""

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
        meta, events, checkpoint = self._rows(
            self.folder / "world.sqlite",
            ("SELECT value FROM meta WHERE key = 'manifest'", ()),
            ("SELECT seq, body, recorded_at FROM events WHERE seq > ? ORDER BY seq", (self.seq,)),
            ("SELECT day, body FROM checkpoints ORDER BY day DESC LIMIT 1", ()),
        )
        self.manifest = json.loads(meta[0][0])
        if checkpoint and (not self.state or checkpoint[0][0] != self.closed):
            self.state, self.closed = json.loads(checkpoint[0][1]), checkpoint[0][0]
        for seq, body, at in events:
            self._read(json.loads(body), seconds(at))
            self.seq = seq
        status = self.folder / "keeper.json"
        due = json.loads(status.read_text(encoding="utf-8")).get("next_at") if status.is_file() else None
        self.next_at = seconds(due) if due else None
        self._read_ledger()
        self._read_log()
        if time.time() - self.service_at > 15:
            self.service, self.service_at = service_state(), time.time()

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
        elif kind == "agent_woke":
            self._add(event, at, p["agent_id"], "bangun", "dim")
        elif kind == "goal_changed":
            text = f": {clean(p['version']['text'])}" if p["op"] in ("create", "revise") else ""
            self._add(event, at, p["agent_id"], GOALS.get(p["op"], clean(p["op"])) + text, "aksen")
        elif kind == "plan_closed" and p["reason"] != "replaced":
            self._add(event, at, p["agent_id"], f"rencana {PLAN_ENDS.get(p['reason'], clean(p['reason']))}", "dim")
        elif kind == "note_changed":
            self.notes[p["agent_id"]].append({"day": day, "text": clean(p["version"]["text"]), "op": p["op"]})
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
        elif self.next_at and time.time() - self.next_at > 600 and self.closed < target:
            found.append(f"hari {self.closed + 1} terlambat {int((time.time() - self.next_at) / 60)} menit")
        return found


def service_state() -> str:
    try:
        done = subprocess.run(["systemctl", "is-active", "first-commit-coba"], capture_output=True, text=True, timeout=3)
        return done.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


class View:
    def __init__(self, world: World, target: int):
        self.world, self.target = world, target
        self.page, self.scroll, self.pick, self.at_day, self.help = "dunia", 0, 0, None, False
        self.beside: int | None = None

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
        elif name in ("tab", "shift-tab"):
            step = 1 if name == "tab" else -1
            self.page, self.scroll = PAGES[(PAGES.index(self.page) + step) % len(PAGES)], 0
        elif name in ("up", "k", "down", "j"):
            step = -1 if name in ("up", "k") else 1
            if self.page == "individu" and self.world.beings:
                self.pick, self.scroll = (self.pick + step) % len(self.world.beings), 0
            else:
                self.scroll = max(0, self.scroll + step)
        elif name in ("pgup", "pgdn"):
            self.scroll = max(0, self.scroll + (10 if name == "pgdn" else -10))
        elif name in ("home", "g"):
            self.scroll, self.at_day = 0, None
        elif name in ("left", "right") and self.page == "linimasa":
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
        mark = {"active": ("● berjalan", "baik"), "": ("○ status tidak diketahui", "dim")}.get(world.service, (f"● {world.service}", "bahaya"))
        if world.closed >= self.target:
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
        elif world.next_at and world.closed < self.target:
            left = int(world.next_at - time.time())
            text = f"hari {world.closed + 1} dibuka {left // 60}:{left % 60:02d} lagi" if left > 0 else f"hari {world.closed + 1} segera dibuka"
            line.append((f"  ·  {text}", ""))
        return line

    def _keys(self, width: int, rest: int) -> Line:
        extra = {"individu": "↑↓ pilih individu · PgUp PgDn gulir", "linimasa": "←→ ganti hari · ↑↓ gulir"}.get(self.page, "↑↓ gulir")
        text = f" 1-5 halaman · {extra} · ? bantuan · q keluar"
        more = f"↓ {rest} baris lagi " if rest > 0 else ""
        text = cut(text, max(0, width - wide(more) - 1))
        return [(text, "dim"), (" " * max(1, width - wide(text) - wide(more)), ""), (more, "aksen")]

    def _help(self) -> list[Line]:
        rows = [
            ("1 sampai 5", "buka halaman langsung"), ("Tab", "halaman berikutnya"), ("↑ ↓", "gulir, atau pilih individu di halaman Individu"),
            ("PgUp PgDn", "gulir sepuluh baris"), ("← →", "hari sebelumnya atau berikutnya di Linimasa"),
            ("Home", "kembali ke paling atas dan ke hari terbaru"), ("q", "keluar"),
        ]
        lines: list[Line] = [[("Bantuan", "bold")], []]
        lines += [[(pad(key, 14), "aksen"), (text, "")] for key, text in rows]
        lines += [[], [("Tampilan ini hanya membaca. Menutupnya tidak memengaruhi dunia.", "dim")],
                  [("Peta dan bawaan menunjukkan keadaan pada akhir hari terakhir yang ditutup.", "dim")],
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
        if len(places) > 5 or "wood" in next(iter(places.values()))["stock"]:
            for name, place in places.items():
                tools = [NAMES[t["kind"]] for t in self.world.state.get("tools", {}).values() if t["holder"] == name]
                left = f"{pile_text(place['stock'])}{f' · alat: {chr(44).join(tools)}' if tools else ''}"
                lines.append([(f"{name}  ", "bold"), (pad(left, max(20, width - 48)), ""), (" ".join(row[0][0] for row in self._here(name)) or "kosong", "aksen")])
            lines.append([(f"Keadaan akhir hari {self.world.closed}.", "dim")])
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
        table: list[Line] = [[("     lokasi  bawa alat  energi  rencana", "dim")]]
        for n, (name, b) in enumerate(self.world.beings.items()):
            plan = b.get("plan")
            doing = f"tidur s.d. H{b['resting_until']}" if b.get("resting_until") else f"{plan['position']}/{len(plan['steps'])} langkah" if plan else "-"
            text = f"{name}  {b['place_id']:<6}{sum(b['carrying'].values()):>4}{len(self._tools(name)):>5}{b['energy_ae']:>9}  {doing}"
            table.append([(("› " if n == self.pick % len(self.world.beings) else "  ") + text, "pilih" if n == self.pick % len(self.world.beings) else "")])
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
            lines += wrap(", ".join(f"{k} = {NAMES.get(v, 'tidak ada')}" for k, v in tried.items()), width, [("  coba ", "dim")])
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
        lines: list[Line] = [[(f"{len(world.messages)} pesan, {len(pairs)} pasangan", "bold")]]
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
        costs, results = world.costs[day], world.outcomes[day]
        at = f", mulai {when(rows[0]['at'])} WIB" if rows else ""
        lines: list[Line] = [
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

    # Pilot

    def _page_pilot(self, width: int, room: int) -> list[Line]:
        world, book = self.world, self.world.ledger
        lines: list[Line] = [[("Biaya", "aksen")]]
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
        lines += [[], [("Jawaban sampai sekarang", "aksen"), ("  (penilaian resmi baru sesudah hari terakhir)", "dim")]]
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
                 "cancel_plan": "membatalkan rencana", "observe": "mengamati", "rest": "tidur", "no_op": "diam", "combine": "menggabungkan", "continue_plan": "melanjutkan rencana"}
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
             "awas": curses.COLOR_YELLOW, "bahaya": curses.COLOR_RED}
    if curses.has_colors():
        curses.use_default_colors()
        if curses.COLORS >= 256:
            pairs = {"aksen": 80, "water": 75, "fiber": 114, "baik": 114, "awas": 221, "bahaya": 203}
        for n, (name, color) in enumerate(pairs.items(), 1):
            curses.init_pair(n, color, -1)
            styles[name] = curses.color_pair(n) | (curses.A_BOLD if name == "bahaya" else 0)
    keys = {curses.KEY_UP: "up", curses.KEY_DOWN: "down", curses.KEY_LEFT: "left", curses.KEY_RIGHT: "right", curses.KEY_PPAGE: "pgup",
            curses.KEY_NPAGE: "pgdn", curses.KEY_HOME: "home", curses.KEY_BTAB: "shift-tab", 9: "tab", 3: "ctrl-c"}
    screen.timeout(1000)
    read = 0.0
    while True:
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
    parser.add_argument("--cetak", choices=PAGES, help="cetak satu halaman sebagai teks lalu selesai")
    parser.add_argument("--ukuran", default="120x40", help="lebar x tinggi untuk --cetak")
    args = parser.parse_args(argv)
    view = View(World(args.world, args.ledger, args.catatan_fd), args.target)
    if args.cetak:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8")
        view.page = args.cetak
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
