from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

from pydantic import ValidationError

from . import __version__
from .chronos import Engine
from .clock import SystemClock
from .models import RunConfig
from .reducer import ReducerError
from .replay import ReplayMismatch, replay
from .report import find_agent, render_case, render_summary
from .runs import create_run, export, find_run, open_store
from .scenario import load_fixtures, load_scenario

STATUS_TEXT = {"paused": "dijeda", "reached": "berhenti di target", "finished": "selesai"}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="first-commit")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)

    def command(name: str, text: str, needs_run: bool = True) -> argparse.ArgumentParser:
        sub = commands.add_parser(name, help=text)
        sub.add_argument("--runs-dir", type=Path, default=Path("runs"))
        if needs_run:
            sub.add_argument("--run", default="latest")
        return sub

    run = command("run", "buat dunia baru dan jalankan", needs_run=False)
    run.add_argument("--scenario", default="pasar_fajar")
    run.add_argument("--mode", choices=["fixture", "live"], default="fixture")
    run.add_argument("--policy", choices=["baseline", "hoarder"], default="baseline")
    run.add_argument("--fixtures", help="nama berkas respons contoh")
    run.add_argument("--seed", type=int, default=42)
    run.add_argument("--days", type=int, help="panjang dunia, bawaan dari skenario")
    run.add_argument("--until", type=int, help="berhenti setelah hari ini tanpa menutup dunia")
    run.add_argument("--seconds-per-day", type=float, default=0.0)

    command("resume", "lepas jeda dan lanjutkan sampai akhir")
    command("pause", "minta proses yang berjalan untuk berhenti")
    command("step-day", "proses satu hari")
    command("next-event", "proses satu kejadian")
    until = command("run-until", "jalankan sampai hari tertentu")
    until.add_argument("--day", type=int, required=True)

    report = command("report", "tampilkan laporan atau satu kasus rumah tangga")
    report.add_argument("--agent", help="id atau nama rumah tangga")
    report.add_argument("--day", type=int)

    again = command("replay", "putar ulang rekaman dan cocokkan")
    again.add_argument("--from-day", type=int, default=0)
    again.add_argument("--offline", action="store_true", help="replay selalu offline")
    return parser


def _run(args: argparse.Namespace) -> None:
    if args.mode == "live":
        raise ValueError("mode live belum tersedia sebelum PR 04")
    scenario = load_scenario(args.scenario)
    config = RunConfig(
        seed=args.seed,
        policy=args.policy,
        days=scenario.days if args.days is None else args.days,
        seconds_per_day=args.seconds_per_day,
    )
    fixtures = load_fixtures(args.fixtures) if args.fixtures else []
    path, engine = create_run(args.runs_dir, scenario, config, fixtures, SystemClock())
    print(f"run {path.name}")
    _advance(path, engine, args.until)


def _advance(path: Path, engine: Engine, day: int | None) -> None:
    try:
        status = STATUS_TEXT[engine.run_until(day)]
    except KeyboardInterrupt:
        status = "dihentikan operator"
    _finish(path, engine, status)


def _finish(path: Path, engine: Engine, status: str) -> None:
    summary = export(path, engine.store)["summary"]
    print(f"hari {engine.state.day}/{engine.state.horizon} · {status} · {engine.state.log_seq} event · mode fixture")
    print(f"skor {summary['score']}/{summary['max_score']} · kekurangan {summary['shortage_count']}")
    engine.store.close()


def _existing(args: argparse.Namespace) -> None:
    path = find_run(args.runs_dir, args.run)
    clock = SystemClock()
    store = open_store(path, clock)
    if args.command == "pause":
        store.paused = True
        store.close()
        print(f"jeda diminta untuk {path.name}")
        return
    if args.command == "report":
        if (args.agent is None) != (args.day is None):
            raise ValueError("--agent dan --day dipakai bersama")
        if args.agent:
            manifest = store.manifest()
            print(render_case(manifest, store.events(), find_agent(manifest, args.agent), args.day))
        else:
            print(render_summary(export(path, store)))
        store.close()
        return
    if args.command == "replay":
        result = replay(store, args.from_day)
        store.close()
        print(
            f"replay cocok · hari {result.from_day} sampai {result.to_day} · "
            f"{result.events} event identik · 0 tagihan"
        )
        return
    if args.command == "resume":
        store.paused = False
    engine = Engine(store, clock)
    if args.command in ("resume", "run-until"):
        _advance(path, engine, getattr(args, "day", None))
    elif args.command == "step-day":
        engine.step_day()
        _finish(path, engine, "satu hari diproses")
    else:
        item = engine.next_event()
        _finish(path, engine, item.item_id if item else "tidak ada kejadian tersisa")


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    args = build_parser().parse_args(argv)
    try:
        _run(args) if args.command == "run" else _existing(args)
    except (LookupError, OSError, ValueError, ValidationError, ReducerError, ReplayMismatch, sqlite3.Error) as error:
        print(f"gagal: {error}", file=sys.stderr)
        return 1
    return 0
