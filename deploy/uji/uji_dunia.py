"""Menjalankan beberapa dunia uji bergantian, satu hari demi satu hari, dan berhenti sebelum plafon bersama terlewati.

python uji_dunia.py RUMAH INDUK --hari 280 --plafon-ae 400000 --dunia banding-1=merapikan --dunia coretan-1=coretan

Induk boleh berbeda per dunia, dengan nama berkas di RUMAH: --dunia lanjut-1=pemeriksa@pemeriksa-1.sqlite

Tiap dunia punya ledger sendiri di RUMAH/NAMA/private. Aman dihentikan dan dijalankan lagi: dunia yang selesai dilewati."""

from __future__ import annotations

import argparse
import json
import sqlite3
import time
from dataclasses import dataclass, replace
from decimal import Decimal
from pathlib import Path
from typing import Any

from first_commit.clock import SystemClock
from first_commit.keeper import Keeper, Turn
from first_commit.live import LiveAccess
from first_commit.settings import load_settings
from first_commit.worlds.natural_prompt import VARIANTS

PEOPLE, WORST_REQUEST_AE = 10, 1_700
LOST_DAYS = 5


@dataclass
class World:
    name: str
    keeper: Any
    ledger: Path
    done: bool = False
    troubles: int = 0


def spent(ledger: Path) -> int:
    """Biaya akhir, atau biaya terburuk untuk permintaan yang belum jelas."""
    if not ledger.is_file():
        return 0
    db = sqlite3.connect(f"{ledger.resolve().as_uri()}?mode=ro", uri=True, timeout=10)
    try:
        query = "SELECT COALESCE(SUM(COALESCE(s.actual_ae, r.reserved_ae)), 0) FROM reservations r LEFT JOIN settlements s USING (attempt_id) WHERE r.status != 'released'"
        return db.execute(query).fetchone()[0]
    finally:
        db.close()


def play(worlds: list[World], cap_ae: int, log=print, sleep=time.sleep) -> str:
    """Satu putaran memberi setiap dunia satu hari. Mengembalikan alasan berhenti."""
    while waiting := [w for w in worlds if not w.done]:
        for world in waiting:
            total = sum(spent(w.ledger) for w in worlds)
            if total + PEOPLE * WORST_REQUEST_AE > cap_ae:
                return f"plafon: terpakai {total} dari {cap_ae}"
            turn: Turn = world.keeper.turn()
            world.keeper._note(turn)
            log(f"{world.name} · {turn.note} · {total}")
            if turn.note.startswith("selesai"):
                world.done = True
            elif turn.note.startswith("hari "):
                world.troubles = 0
            elif not turn.note.startswith("menunggu hari berikutnya"):
                world.troubles += 1
                if world.troubles >= LOST_DAYS:
                    return f"{world.name} tertahan: {turn.note}"
                sleep(min(turn.wait_seconds, 60))
        sleep(1)
    return "selesai: semua dunia"


def prepare(home: Path, parent: Path, name: str, variant: str, last_day: int, clock: Any) -> World:
    folder = home / name
    (folder / "private").mkdir(parents=True, exist_ok=True)
    base = load_settings()
    settings = base.model_copy(
        update={
            "live": True, "variant": variant, "cycle_cap_usd": Decimal(40), "run_cap_usd": Decimal(15), "run_cap_calls": 100_000, "budget_off": True,
            "token_cap": None, "last_day": last_day, "continue_from": parent,
        }
    )
    access = replace(LiveAccess.from_settings(settings), ledger_path=folder / "private/billing.sqlite", runs_dir=folder / "runs")
    keeper = Keeper(
        folder / "runs", name, settings.seed, 0.02, clock, lambda: access, None, log=lambda line: None, prompt_version=VARIANTS[variant],
        last_day=last_day, continue_from=parent,
    )
    (folder / "tampilan.json").write_text(json.dumps({"induk": str(parent), "hari": last_day}), encoding="utf-8")
    return World(name, keeper, access.ledger_path)


def parse(pair: str, home: Path, parent: Path) -> tuple[str, str, Path]:
    """NAMA=VARIAN atau NAMA=VARIAN@BERKAS_INDUK."""
    name, _, rest = pair.partition("=")
    variant, _, other = rest.partition("@")
    source = home / other if other else parent
    if not name or variant not in VARIANTS or Path(other).name != other or not source.is_file():
        raise SystemExit(f"dunia {pair} tidak bisa dibaca")
    return name, variant, source


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("home", type=Path)
    parser.add_argument("parent", type=Path)
    parser.add_argument("--hari", type=int, required=True)
    parser.add_argument("--plafon-ae", type=int, required=True)
    parser.add_argument("--dunia", action="append", required=True, help="NAMA=VARIAN[@INDUK]")
    args = parser.parse_args()
    status = args.home / "keadaan.json"

    def say(line: str) -> None:
        print(line, flush=True)
        status.write_text(json.dumps({"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "note": line}), encoding="utf-8")

    clock = SystemClock()
    wanted = [parse(pair, args.home, args.parent) for pair in args.dunia]
    worlds = [prepare(args.home, source, name, variant, args.hari, clock) for name, variant, source in wanted]
    say(play(worlds, args.plafon_ae, say))


if __name__ == "__main__":
    main()
