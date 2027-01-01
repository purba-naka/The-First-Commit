from __future__ import annotations

import argparse
import signal
import sqlite3
import sys
from dataclasses import replace
from decimal import Decimal
from functools import partial
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from . import __version__
from .aether import Ledger, LedgerError
from .assembly import create_assembly_design, laws_of, run_assembly
from .backup import create_backup, readiness, restore_backup
from .bias import check_bias, render_bias
from .channel import Channel, run_pair
from .chronicle import check_link, read_archive, worlds, write_chronicle
from .chronos import LEDGER_NAME, Engine
from .clock import SystemClock
from .contact import create_contact_design, run_contact
from .costs import read_standing
from .endurance import create_endurance_design, run_endurance
from .estimate import estimate_natural, render_estimate
from .experiment import ExperimentStopped, create_design, run_experiment
from .files import as_markdown
from .fork import create_fork, origin_from_archive, origin_from_run
from .hiring import create_hiring_design, list_contracts, run_hiring
from .keeper import AlreadyKept, Keeper, outlook, read_status, utc
from .lineage import create_lineage_design, render_family, run_lineage
from .live import LIVE_LEDGER, LiveAccess, account, reconcile, verify_price
from .load import load_test
from .models import GenesisSpec, Intervention, RunConfig, SpeechSpec, SunSpec, TokenLimits
from .observer import daily_observer, natural_report, origin_label, render_day, write_natural
from .observer import render_summary as render_summary_natural
from .pricing import load_catalog, max_cost_ae
from .reducer import ReducerError
from .replay import ReplayMismatch, replay
from .report import find_agent, render_case, render_statement, render_summary
from .routing import snapshot
from .runs import (
    DB_NAME,
    create_natural_run,
    create_run,
    export,
    find_run,
    fork_opening,
    new_run_id,
    open_laboratory,
    open_store,
    reopen,
)
from .scenario import load_fixtures, load_natural_fixture, load_scenario
from .selfhood import create_selfhood_design, run_selfhood
from .service import LOG, GatewayHost, RemoteAccess, close_log, open_log, serve
from .settings import API_KEY_NAME, day_minutes, load_settings
from .skills import (
    disable_skill,
    load_catalog_file,
    parse_proposal,
    published,
    render_stories,
    value_skill,
    verify_skill,
)
from .store import RunStore
from .timelines import compare_worlds, create_timeline_design, render_comparison, run_timelines
from .trials import (
    WINDOWS,
    TrialPostponed,
    claim_rights,
    create_trial,
    load_state,
    locked_state,
    return_rights,
    run_trial,
    save_state,
)
from .worlds import LABORATORY, NATURAL, SUPPORTED, UnsupportedWorld
from .worlds.natural_prompt import NATURAL_PROMPT, NATURAL_PROMPTS, VARIANTS
from .worlds.natural_types import GUIDE_FILE, NaturalConfig

SAMPLE_LIMITS = TokenLimits(max_input_tokens=1000, max_output_tokens=250)
REASONING_TEXT = {True: "bisa mati", False: "selalu aktif", None: "belum dicek"}
STATUS_TEXT = {"paused": "dijeda", "reached": "berhenti di target", "finished": "selesai"}


HELD = 3
FAILURES = (
    LookupError,
    OSError,
    ValueError,
    ValidationError,
    LedgerError,
    ReducerError,
    ReplayMismatch,
    ExperimentStopped,
    TrialPostponed,
    AlreadyKept,
    sqlite3.Error,
)


def live_access() -> LiveAccess:
    return LiveAccess.from_settings(load_settings())


def live_access_for(runs_dir: Path) -> LiveAccess:
    return replace(live_access(), runs_dir=runs_dir)


def engine_access(args: argparse.Namespace) -> LiveAccess | RemoteAccess:
    return RemoteAccess() if args.via_gateway else live_access_for(args.runs_dir)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="first-commit")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)

    def command(name: str, text: str, needs_run: bool = True) -> argparse.ArgumentParser:
        sub = commands.add_parser(name, help=text)
        sub.add_argument("--runs-dir", type=Path, default=Path("runs"))
        if needs_run:
            sub.add_argument("--run", default="latest")
        if name in ("run", "fork", "resume", "step-day", "next-event", "run-until"):
            sub.add_argument("--via-gateway", action="store_true", help="mode live: kirim lewat proses first-commit gateway")
        return sub

    run = command("run", "buat dunia baru dan jalankan", needs_run=False)
    run.add_argument("--world", default=LABORATORY, help="laboratory (bawaan) atau natural")
    run.add_argument("--guidance", help="laboratory memakai experiment, natural memakai observe")
    run.add_argument("--scenario", help="khusus laboratory, bawaan pasar_fajar")
    run.add_argument("--mode", choices=["fixture", "live"], default="fixture")
    run.add_argument("--policy", choices=["baseline", "hoarder", "instinct", "idle"], help="khusus laboratory")
    run.add_argument("--fixtures", help="nama berkas respons contoh")
    run.add_argument("--seed", type=int, default=42)
    run.add_argument("--days", type=int, help="panjang dunia, bawaan dari skenario")
    run.add_argument("--until", type=int, help="berhenti setelah hari ini tanpa menutup dunia")
    run.add_argument("--seconds-per-day", type=float, default=0.0)
    run.add_argument("--api-agents", help="khusus laboratory, mode live: rumah tangga yang memakai API, bawaan h01")
    run.add_argument("--prompt", choices=NATURAL_PROMPTS, help=f"khusus natural, bawaan {NATURAL_PROMPT}")
    run.add_argument(
        "--option-order", choices=["baku", "terbalik", "undi"],
        help="khusus natural: urutan daftar tindakan di prompt, bawaannya diundi per individu per hari",
    )
    run.add_argument("--no-observer", action="store_true", help="natural: jangan menulis laporan harian selama dunia berjalan")
    run.add_argument(
        "--strategy", choices=["planned", "daily", "chosen"],
        help="planned: aturan selalu membangunkan saat krisis, daily: tiap hari, chosen: hanya pemicu pilihan warga",
    )
    run.add_argument("--use-routing", action="store_true", help="mode live: pilih model per jenis tugas dari bukti")
    run.add_argument("--routing-dir", type=Path, default=Path("routing"))
    run.add_argument("--skill", action="append", default=[], help="skill dari katalog yang dipakai semua warga")
    run.add_argument("--memory", action="store_true", help="warga mencatat pengalaman")
    run.add_argument("--stories", action="store_true", help="warga saling meneruskan cerita")
    run.add_argument("--genesis", action="store_true", help="warga menua, melahirkan dan mewariskan")
    run.add_argument("--portraits", action="store_true", help="warga menulis jati dirinya")
    run.add_argument("--speech", choices=["murah", "mahal"], help="warga meminta barang dengan kata, berbiaya murah atau mahal")
    run.add_argument("--daily-ae", type=int, help="jatah Æ sintetis tiap warga per hari, sisanya disimpan matahari")
    run.add_argument("--akasha", type=Path, default=Path("akasha"))
    run.add_argument("--energy-ae", type=int, help="jatah Æ seluruh dunia, bawaan 41666 di laboratory, 100000 di natural")

    command("resume", "lepas jeda dan lanjutkan sampai akhir")
    command("pause", "minta proses yang berjalan untuk berhenti")
    command("step-day", "proses satu hari")
    command("next-event", "proses satu kejadian")
    until = command("run-until", "jalankan sampai hari tertentu")
    until.add_argument("--day", type=int, required=True)

    report = command("report", "tampilkan laporan atau satu kasus rumah tangga")
    report.add_argument("--agent", help="id atau nama rumah tangga")
    report.add_argument("--day", type=int)

    billing = command("billing", "rekonsiliasi biaya per attempt")
    billing.add_argument("--live", action="store_true", help="ledger biaya nyata, bukan ledger contoh milik run")
    billing.add_argument("--invoice-usd", type=Decimal, help="bandingkan dengan nominal faktur provider")
    stop = commands.add_parser("stop-paid", help="hentikan semua pengiriman berbayar")
    stop.add_argument("--reason", default="operator")
    allow = commands.add_parser("allow-paid", help="buka kembali pengiriman berbayar")
    allow.add_argument("--note", help="catatan pemeriksaan untuk menutup semua anomali yang terbuka")
    commands.add_parser("models", help="daftar model, tarif dan status pengaturan .env")
    preflight = commands.add_parser("preflight", help="cek key, saldo dan harga CosmosIn tanpa biaya")
    preflight.add_argument("--keep", action="store_true", help="periksa kesiapan penjaga: 0 siap, 1 pengaturan salah, 3 tertahan")
    preflight.add_argument("--name", help="dunia yang akan dijalankan keep, dipakai bersama --keep")
    preflight.add_argument("--runs-dir", type=Path, default=Path("runs"))
    settle = commands.add_parser("reconcile", help="cocokkan biaya nyata yang masih tertahan")
    settle.add_argument("--decision", help="id keputusan, bila request id diisi manual")
    settle.add_argument("--not-billed", metavar="BUKTI", help="lepas dana tertahan karena provider tidak menagihnya")
    settle.add_argument("--request-id", help="request id dari Dashboard CosmosIn, menu Logs")

    trial = commands.add_parser("experiment", help="bandingkan strategi A, B dan C pada seed yang sama")
    trial.add_argument("--mode", choices=["fixture", "live"], default="fixture")
    trial.add_argument("--scenarios", default="pasar_fajar,pasar_fajar_ketat")
    trial.add_argument("--seeds", default="42,43,44,45,46")
    trial.add_argument("--run-cap-ae", type=int, default=41_666, help="batas Æ yang sama untuk tiap run")
    trial.add_argument("--max-calls", type=int, help="batas panggilan per run live")
    trial.add_argument("--total-cap-ae", type=int, default=0, help="batas Æ seluruh eksperimen, wajib untuk live")
    trial.add_argument("--root", type=Path, default=Path("experiments"))
    trial.add_argument("--resume", metavar="ID", help="lanjutkan eksperimen yang terhenti")

    deals = command("contracts", "daftar kontrak atau riwayat satu tender")
    deals.add_argument("--id", help="id kontrak, misalnya h01-c0011")
    services = commands.add_parser("compare-hiring", help="bandingkan keputusan mandiri, jasa dan tawaran termurah")
    services.add_argument("--scenarios", default="pasar_fajar_ketat,pasar_fajar_geser")
    services.add_argument("--seeds", default="42,43,44,45,46")
    services.add_argument("--root", type=Path, default=Path("experiments"))

    command("family", "silsilah warga dalam satu run")
    heritage = commands.add_parser("lineage", help="bandingkan warisan, mutasi dan sifat acak")
    heritage.add_argument("--seeds", default="42,43,44,45,46")
    heritage.add_argument("--root", type=Path, default=Path("experiments"))
    selfhood = commands.add_parser("selfhood", help="bandingkan warga dengan dan tanpa jati diri")
    selfhood.add_argument("--mode", choices=["fixture", "live"], default="fixture")
    selfhood.add_argument("--seeds", default="42,43,44,45,46")
    selfhood.add_argument("--run-cap-ae", type=int, default=400_000)
    selfhood.add_argument("--max-calls", type=int, default=300)
    selfhood.add_argument("--total-cap-ae", type=int, default=0, help="batas Æ seluruh eksperimen, wajib untuk live")
    selfhood.add_argument("--root", type=Path, default=Path("experiments"))
    selfhood.add_argument("--resume", metavar="ID")
    command("laws", "kronologi kelompok, usulan, suara dan hukum")
    council = commands.add_parser("senate", help="bandingkan tanpa kelompok, merata, beasiswa dan pilihan warga")
    council.add_argument("--scenarios", default="pasar_fajar_ketat,pasar_fajar_geser")
    council.add_argument("--seeds", default="42,43,44,45,46")
    council.add_argument("--root", type=Path, default=Path("experiments"))
    branch = command("fork", "cabangkan dunia dari akhir satu hari lalu jalankan ulang sisanya")
    branch.add_argument("--day", type=int, required=True, help="cabang dimulai setelah hari ini selesai")
    branch.add_argument("--set", action="append", default=[], metavar="ATURAN=NILAI", help="misalnya senate.quorum_percent=30")
    branch.add_argument(
        "--shock", action="append", default=[], metavar="JENIS:HARI[:LAMA[:PERSEN]]",
        help="krisis_energi, hening, matahari_padam atau lupa, misalnya hening:31:30",
    )
    branch.add_argument("--author", default="pemilik", help="pembuat intervensi, dicatat di sejarah")
    branch.add_argument("--stop-below", type=int, help="hentikan intervensi bila layanan di bawah persen ini tiga hari")
    branch.add_argument("--mode", choices=["fixture", "live"], default="fixture", help="live memakai jatah baru dan bisa ditagih")
    branch.add_argument("--until", type=int)
    versus = command("compare", "bandingkan dua dunia yang punya titik cabang sama")
    versus.add_argument("--with", dest="other", required=True, help="run kedua")
    record = command("chronicle", "tulis sejarah tersanitasi ke repo khusus atau periksa isinya")
    record.add_argument("action", choices=["write", "verify"])
    record.add_argument("--root", type=Path, default=Path("chronicle"))
    record.add_argument("--world", help="verify: satu dunia, bawaan semua")
    recover = command("restore", "pulihkan dunia dari arsip secara offline", needs_run=False)
    recover.add_argument("--root", type=Path, default=Path("chronicle"))
    recover.add_argument("--world", required=True)
    recover.add_argument("--day", type=int, required=True)
    recover.add_argument("--until", type=int)
    mail = command("pair", "jalankan dua dunia sambil bertukar surat")
    mail.add_argument("--with", dest="other", required=True, help="run kedua")
    mail.add_argument("--day", type=int, help="berhenti setelah hari ini")
    meeting = commands.add_parser("contact", help="bandingkan dua kota sebelum dan sesudah kontak, dengan kontrol")
    meeting.add_argument("--seeds", default="42,43,44,45,46")
    meeting.add_argument("--root", type=Path, default=Path("experiments"))
    dark = commands.add_parser("endurance", help="uji kota saat energi dipotong, dijeda atau padam")
    dark.add_argument("--seeds", default="42,43,44,45,46")
    dark.add_argument("--root", type=Path, default=Path("experiments"))
    load = commands.add_parser("load-test", help="ukur waktu dan ukuran data untuk populasi besar, tanpa biaya")
    load.add_argument("--sizes", default="10,100,1000")
    load.add_argument("--days", type=int, default=25)
    load.add_argument("--energy-ae", type=int, default=41_666)
    load.add_argument("--grow-energy", action="store_true", help="tambah energi sebanding jumlah warga")
    save = command("backup", "salin semua run dan ledger biaya nyata secara konsisten", needs_run=False)
    save.add_argument("--to", type=Path, required=True)
    load_back = command("restore-backup", "pulihkan backup ke tempat kosong, live tetap tertutup", needs_run=False)
    load_back.add_argument("--from", dest="source", type=Path, required=True)
    bias = commands.add_parser("natural-checks", help="buktikan pengamat tidak mengubah dunia natural, tulis bias_checks.md")
    bias.add_argument("--fixtures", default="natural_observe_demo")
    bias.add_argument("--seed", type=int, default=42)
    bias.add_argument("--days", type=int, default=30)
    bias.add_argument("--to", type=Path, required=True)
    pages = command("files", "tulis berkas pribadi individu natural sebagai .md, satu folder per individu")
    pages.add_argument("--to", type=Path, required=True)
    guess = commands.add_parser("estimate", help="perkiraan biaya terburuk dunia natural, tanpa mengirim apa pun")
    guess.add_argument("--model", help="bawaan dari pengaturan")
    guess.add_argument("--days", type=int, default=30)
    guess.add_argument("--seconds-per-day", type=float, default=600)
    guess.add_argument("--run-cap-usd", type=Decimal)
    guess.add_argument("--max-calls", type=int)
    keep = commands.add_parser("keep", help="jaga satu dunia natural agar hidup terus, untuk server")
    keep.add_argument("--runs-dir", type=Path, default=Path("runs"))
    keep.add_argument("--name", default="dunia")
    keep.add_argument("--mode", choices=["fixture", "live"], default="fixture")
    keep.add_argument("--seed", type=int, help="hanya dipakai saat dunia dibuat, bawaan dari pengaturan")
    keep.add_argument(
        "--minutes-per-day", type=_day_length, help="menit nyata per hari simulasi, bawaan dari pengaturan"
    )
    keep.add_argument("--status", action="store_true", help="tampilkan keadaan terakhir lalu selesai")
    commands.add_parser("check", help="periksa ledger dan biaya tertahan sebelum mode live")
    commands.add_parser("gateway", help="jalankan proses terpisah yang memegang key dan ledger")
    histories = commands.add_parser("timelines", help="bandingkan empat cabang dari masa lalu yang sama")
    histories.add_argument("--scenarios", default="pasar_fajar_ketat,pasar_fajar_geser")
    histories.add_argument("--seeds", default="42,43,44,45,46")
    histories.add_argument("--root", type=Path, default=Path("experiments"))
    command("stories", "rantai cerita dan kesetiaannya pada rekaman asli")
    skill = commands.add_parser("skill", help="verifikasi, nilai atau nonaktifkan aturan bersama")
    skill.add_argument("action", choices=["list", "verify", "value", "disable"])
    skill.add_argument("target", nargs="?", help="berkas usulan atau ID skill")
    skill.add_argument("--experiment", type=Path, help="eksperimen A/B/C pembanding")
    skill.add_argument("--reason", default="dinonaktifkan operator")
    skill.add_argument("--akasha", type=Path, default=Path("akasha"))

    duel = commands.add_parser("trial", help="uji dua cara mengambil keputusan pada situasi yang sama")
    duel.add_argument("--source", type=Path, required=True, help="folder eksperimen sumber situasi")
    duel.add_argument("--category", choices=["routine", "crisis"], required=True)
    duel.add_argument("--comparator", required=True, help="aturan, contoh:KEBIJAKAN atau MODEL@PROMPT")
    duel.add_argument("--candidate", required=True)
    duel.add_argument("--pairs", type=int, default=20, help="pasangan per jendela")
    duel.add_argument("--allow-paid", action="store_true", help="izinkan panggilan berbayar baru")
    duel.add_argument("--cap-ae", type=int, default=0, help="batas Æ uji ini, wajib bila berbayar")
    duel.add_argument("--root", type=Path, default=Path("trials"))
    duel.add_argument("--routing-dir", type=Path, default=Path("routing"))

    again = command("replay", "putar ulang rekaman dan cocokkan")
    again.add_argument("--from-day", type=int, default=0)
    again.add_argument("--offline", action="store_true", help="replay selalu offline")
    return parser


LAB_FLAGS = (
    "scenario", "policy", "api_agents", "strategy", "use_routing", "skill", "memory", "stories", "genesis", "portraits",
    "speech", "daily_ae",
)
LAB_DEFAULTS = {"scenario": "pasar_fajar", "policy": "baseline", "api_agents": "h01", "energy_ae": 41_666}


def _choose_world(args: argparse.Namespace) -> None:
    if args.world not in SUPPORTED:
        raise UnsupportedWorld(f"--world {args.world} tidak dikenal, pilihannya {', '.join(SUPPORTED)}")
    if args.guidance == "gentle":
        raise UnsupportedWorld("--guidance gentle belum tersedia, ditunda sampai isolasi cabang terbukti")
    expected = "observe" if args.world == NATURAL else "experiment"
    if args.guidance not in (None, expected):
        raise UnsupportedWorld(f"--guidance {args.guidance} tidak berlaku untuk dunia {args.world}, pakai {expected}")
    if args.world == NATURAL:
        given = [f"--{name.replace('_', '-')}" for name in LAB_FLAGS if getattr(args, name) not in (None, False, [])]
        if given:
            raise UnsupportedWorld(f"dunia natural menolak {', '.join(given)}, itu aturan laboratory")
        return
    if given := [f"--{name.replace('_', '-')}" for name in ("no_observer", "prompt", "option_order") if getattr(args, name)]:
        raise UnsupportedWorld(f"{', '.join(given)} hanya untuk dunia natural")
    for name, value in LAB_DEFAULTS.items():
        if getattr(args, name) is None:
            setattr(args, name, value)


def _run_natural(args: argparse.Namespace) -> None:
    live, clock = args.mode == "live", SystemClock()
    if live and args.fixtures:
        raise ValueError("mode live tidak memakai respons contoh")
    access = engine_access(args) if live else None
    fixture = None if live else load_natural_fixture(args.fixtures or "natural_observe_demo")
    energy = args.energy_ae
    if energy is None:
        energy = int(access.settings.run_cap_usd * 1_000_000) if live else 100_000
    config = NaturalConfig(
        seed=args.seed,
        days=30 if args.days is None else args.days,
        seconds_per_day=args.seconds_per_day,
        mode=args.mode,
        energy_ae=energy,
        option_order=args.option_order,
    )
    run_id = f"{clock.utcnow():%Y%m%dT%H%M%S%f}Z-natural-s{config.seed}"
    observer = None if args.no_observer else daily_observer(args.runs_dir / run_id)
    path, engine = create_natural_run(
        args.runs_dir, config, clock, fixture, access, run_id, observer, args.prompt or NATURAL_PROMPT
    )
    print(f"run {path.name}")
    print(f"dunia {engine.manifest.world_id} · natural · observe · sumber {origin_label(engine.manifest)}")
    _advance(path, engine, args.until)


def _run(args: argparse.Namespace) -> None:
    _choose_world(args)
    if args.world == NATURAL:
        _run_natural(args)
        return
    scenario = load_scenario(args.scenario)
    access = engine_access(args) if args.mode == "live" else None
    if access and args.fixtures:
        raise ValueError("mode live tidak memakai respons contoh")
    names = {name.lower(): h.agent_id for h in scenario.households for name in (h.agent_id, h.name)}
    chosen = [name.strip().lower() for name in args.api_agents.split(",")] if access else []
    if unknown := [name for name in chosen if name not in names]:
        raise LookupError(f"rumah tangga {', '.join(unknown)} tidak ada")
    routing_path = args.routing_dir / "live.json"
    if args.use_routing and not access:
        raise ValueError("--use-routing hanya untuk mode live")
    if args.use_routing and not routing_path.is_file():
        raise FileNotFoundError(f"belum ada bukti di {routing_path}")
    clock = SystemClock()
    run_id, claimed_at = new_run_id(clock, scenario, args.seed), clock.utcnow().isoformat()
    rights = claim_rights(routing_path, "live", run_id, claimed_at)[0] if args.use_routing else None
    routes, grants = snapshot(rights) if rights else ({}, {})
    for change in rights.history if rights else []:
        if change.at == claimed_at and change.action == "dicabut":
            print(f"hak {change.category} dicabut: {change.detail}")
    config = RunConfig(
        seed=args.seed,
        policy=args.policy,
        days=scenario.days if args.days is None else args.days,
        seconds_per_day=args.seconds_per_day,
        energy_ae=args.energy_ae,
        mode=args.mode,
        model_id=access.settings.model if access else None,
        api_agents=sorted({names[name] for name in chosen}),
        strategy=args.strategy or ("planned" if rights else None),
        memory=args.memory,
        genesis=GenesisSpec() if args.genesis else None,
        portraits=args.portraits,
        speech=SpeechSpec(cost=args.speech) if args.speech else None,
        sun=SunSpec(daily_ae=args.daily_ae, start_ae=1_000) if args.daily_ae is not None else None,
        storytelling=args.stories,
        skills=[published(args.akasha, key) for key in args.skill],
        skill_users=sorted(h.agent_id for h in scenario.households) if args.skill else [],
        routes=routes,
        grants=grants,
    )
    fixtures = load_fixtures(args.fixtures) if args.fixtures else []
    try:
        path, engine = create_run(args.runs_dir, scenario, config, fixtures, clock, access, run_id)
    except BaseException:
        if grants:
            return_rights(routing_path, "live", rights, run_id, clock.utcnow().isoformat())
        raise
    if rights:
        print("rute  " + ", ".join(f"{c}: {grants[c].candidate if c in grants else name}" for c, name in routes.items()))
    print(f"run {path.name}")
    if access:
        print(f"prompt {engine.manifest.prompt_version}")
    if access and config.genesis:
        shared = config.energy_ae // len(scenario.households) * len(scenario.households)
        print(f"hak energi {shared} Æ dibagi ke {len(scenario.households)} warga, izin API hanya {', '.join(config.api_agents)}")
    _advance(path, engine, args.until)


def _experiment(args: argparse.Namespace) -> None:
    clock = SystemClock()
    if args.resume:
        path = args.root / args.resume
        access = live_access() if args.resume.endswith("-live") else None
    else:
        access = live_access() if args.mode == "live" else None
        if access and (args.total_cap_ae < 1 or not args.max_calls):
            raise ValueError("eksperimen live butuh --total-cap-ae dan --max-calls")
        if access and (missing := access.settings.missing_for_live()):
            raise ValueError(f"mode live belum siap: {', '.join(missing)}")
        path, _ = create_design(
            args.root,
            args.scenarios.split(","),
            [int(seed) for seed in args.seeds.split(",")],
            clock,
            args.run_cap_ae,
            args.total_cap_ae,
            args.max_calls,
            access.settings.model if access else None,
        )
    print(f"eksperimen {path.name}", flush=True)
    run_experiment(path, clock, access, lambda line: print(line, flush=True))
    print(f"hasil: {path / 'decision.md'}")


def _compare_hiring(args: argparse.Namespace) -> None:
    clock = SystemClock()
    seeds = [int(seed) for seed in args.seeds.split(",")]
    path, _ = create_hiring_design(args.root, args.scenarios.split(","), seeds, clock)
    run_hiring(path, clock, lambda line: print(line, flush=True))
    print(f"hasil: {path / 'decision.md'}")


def _skill(args: argparse.Namespace) -> None:
    clock = SystemClock()
    if args.action == "list":
        entries = load_catalog_file(args.akasha / "catalog.json").entries
        for key, entry in sorted(entries.items()):
            print(f"{key:<22} {entry.status:<10} skor {entry.score_gain:+g}  terburuk {entry.worst_gain:+g}  {entry.note}")
        if not entries:
            print("katalog masih kosong")
        return
    if args.target is None:
        raise ValueError(f"skill {args.action} butuh target")
    if args.action == "verify":
        entry, rows = verify_skill(args.akasha, parse_proposal(Path(args.target).read_text(encoding="utf-8")), clock)
        print(f"{entry.skill.key}: {entry.status}, {entry.note}")
        print(f"{len(rows)} dunia uji, median skor {entry.score_gain:+g}, median rumah terburuk {entry.worst_gain:+g}")
    elif args.action == "value":
        if args.experiment is None:
            raise ValueError("skill value butuh --experiment")
        book, _ = value_skill(args.akasha, args.target, args.experiment, clock)
        print(f"hasil bersih {book.net_ae} Æ untuk {len(book.savings)} dunia")
    else:
        disable_skill(args.akasha, args.target, args.reason)
        print(f"{args.target} dinonaktifkan")


def _selfhood(args: argparse.Namespace) -> None:
    clock = SystemClock()
    live = args.resume.endswith("-live") if args.resume else args.mode == "live"
    access = live_access() if live else None
    if access and (missing := access.settings.missing_for_live()):
        raise ValueError(f"mode live belum siap: {', '.join(missing)}")
    if args.resume:
        path = args.root / args.resume
    else:
        if live and args.total_cap_ae < 1:
            raise ValueError("eksperimen live butuh --total-cap-ae")
        path, _ = create_selfhood_design(
            args.root,
            [int(seed) for seed in args.seeds.split(",")],
            clock,
            args.run_cap_ae,
            args.max_calls,
            args.total_cap_ae,
            access.settings.model if access else None,
        )
    print(f"eksperimen {path.name}", flush=True)
    run_selfhood(path, clock, access, lambda line: print(line, flush=True))
    print(f"hasil: {path / 'decision.md'}")


def _trial(args: argparse.Namespace) -> None:
    access = None
    if args.allow_paid:
        access = live_access()
        if missing := access.settings.missing_for_live():
            raise ValueError(f"mode live belum siap: {', '.join(missing)}")
        if args.cap_ae < 1:
            raise ValueError("uji berbayar butuh --cap-ae")
    clock = SystemClock()
    path, design = create_trial(
        args.root,
        args.source,
        args.category,
        args.comparator,
        args.candidate,
        clock,
        args.pairs,
        args.cap_ae,
        args.allow_paid,
    )
    state_path = args.routing_dir / f"{design.mode}.json"
    with locked_state(state_path):
        evidence, state, _ = run_trial(path, clock, load_state(state_path, design.mode), access)
        save_state(state_path, state)
    for e in evidence:
        print(
            f"jendela {e.window}/{WINDOWS}  {e.comparator} {e.comparator_percent:.0f}%  "
            f"{e.candidate} {e.candidate_percent:.0f}%  selisih {e.gain:+.0f} poin"
        )
    for change in state.history:
        if change.trial_id == design.trial_id:
            print(f"{change.action}: {change.detail}")
    print(f"hasil: {path / 'card.md'}")


def _changes(pairs: list[str]) -> dict[str, Any]:
    changes = {}
    for pair in pairs:
        key, found, value = pair.partition("=")
        if not found:
            raise ValueError(f"--set {pair} harus berbentuk ATURAN=NILAI")
        changes[key.strip()] = int(value) if value.strip().isdecimal() else value.strip()
    return changes


def _shock(text: str, author: str, stop_below: int | None) -> dict[str, Any]:
    kind, day, days, percent, *rest = [*text.split(":"), "", "", ""][:5]
    if not day or any(rest):
        raise ValueError(f"--shock {text} harus berbentuk JENIS:HARI[:LAMA[:PERSEN]]")
    return Intervention(
        intervention_id=f"{kind}-{day}",
        author=author,
        kind=kind,
        from_day=int(day),
        days=int(days) if days else None,
        percent=int(percent) if percent else 100,
        stop_below_percent=stop_below,
    ).model_dump(mode="json")


def _gateway() -> None:
    access = live_access()
    if missing := access.settings.missing_for_live():
        raise ValueError(f"mode live belum siap: {', '.join(missing)}")
    log = open_log()
    host = GatewayHost(access, SystemClock(), log)
    print(f"gateway memegang key dan ledger · log {LOG} · Ctrl+C untuk berhenti", flush=True)
    try:
        serve(host)
    except KeyboardInterrupt:
        print("gateway berhenti")
    finally:
        host.close()
        close_log(log)


def _check() -> None:
    found = readiness(LIVE_LEDGER, SystemClock())
    print("siap live" if found["ready"] else "jalankan mode offline saja")
    for reason in found["reasons"]:
        print(f"  {reason}")


def _restore_backup(args: argparse.Namespace) -> None:
    found = restore_backup(args.source, args.runs_dir, LIVE_LEDGER, SystemClock())
    print(f"{found['runs']} run dipulihkan")
    if found["ledger"]:
        print(f"ledger biaya nyata dipulihkan, {len(found['pending'])} biaya tanpa status jelas, {len(found['problems'])} masalah audit")
        for name, count in found["partial"].items():
            print(f"PARSIAL: {count} keputusan berbayar di {name} tidak punya jawaban. Tidak dikirim ulang, akan tercatat unknown")
        print("mode live ditutup sampai ledger dicocokkan dengan provider, lihat first-commit check")
    if found["gap"]:
        print(f"PERINGATAN: {found['gap']}")


def _day_length(text: str) -> float:
    try:
        return float(day_minutes(text))
    except ValueError as error:
        raise argparse.ArgumentTypeError(str(error)) from None


def _keep(args: argparse.Namespace) -> None:
    if args.status:
        found = read_status(args.runs_dir / args.name)
        if not found:
            raise LookupError(f"dunia {args.name} belum pernah dijaga di {args.runs_dir}")
        print(f"{args.name} · hari {found.get('day', 0)} · {found.get('note', 'belum ada catatan')}")
        print(f"dicatat {found.get('noted_at', '-')} · hari berikutnya {found.get('next_at', '-')}")
        return
    settings, live = load_settings(), args.mode == "live"
    keeper = Keeper(
        args.runs_dir,
        args.name,
        settings.seed if args.seed is None else args.seed,
        float(settings.minutes_per_day) if args.minutes_per_day is None else args.minutes_per_day,
        SystemClock(),
        partial(live_access_for, args.runs_dir) if live else None,
        None if live else load_natural_fixture("natural_observe_demo"),
        log=lambda line: print(line, flush=True),
        prompt_version=VARIANTS[settings.variant],
        last_day=settings.last_day,
        continue_from=settings.continue_from,
    )
    for name in ("SIGTERM", "SIGINT"):
        signal.signal(getattr(signal, name), keeper.stop)
    keeper.run()
    print("penjaga berhenti", flush=True)


def _estimate(args: argparse.Namespace) -> None:
    settings = load_settings()
    model = args.model or settings.model
    if model is None:
        raise ValueError("pilih model lewat --model atau FIRST_COMMIT_MODEL")
    if model not in load_catalog():
        raise LookupError(f"model {model} tidak ada di katalog")
    cap, calls = args.run_cap_usd or settings.run_cap_usd, args.max_calls or settings.run_cap_calls
    print(render_estimate(estimate_natural(load_catalog()[model], args.days, cap, calls, args.seconds_per_day)))


def _files(args: argparse.Namespace) -> None:
    with RunStore.read_only(find_run(args.runs_dir, args.run) / DB_NAME) as store:
        if store.manifest().world_kind != NATURAL:
            raise LookupError("berkas pribadi hanya ada di dunia natural")
        state = store.checkpoint()
    written = 0
    for name, being in state.beings.items():
        boxed, guide = bool(being.desk and being.desk.boxes), being.desk and being.desk.guide
        for title, file in (being.desk.files if being.desk else {}).items():
            page = args.to / name / (f"AKU-{title}.md" if boxed else title)
            page.parent.mkdir(parents=True, exist_ok=True)
            page.write_text(as_markdown(title, file), encoding="utf-8", newline="\n")
            written += 1
        if guide:
            page = args.to / name / GUIDE_FILE
            page.parent.mkdir(parents=True, exist_ok=True)
            page.write_text(f"# {GUIDE_FILE}\n\n{guide}\n", encoding="utf-8", newline="\n")
            written += 1
    print(f"{written} berkas sampai hari {state.day} di {args.to}" if written else f"belum ada berkas pribadi sampai hari {state.day}")


def _load_test(args: argparse.Namespace) -> None:
    sizes = [int(size) for size in args.sizes.split(",")]
    print("warga  energi Æ     detik/hari  event/hari  MB/hari  berpikir %  layanan %")
    for size in sizes:
        r = load_test([size], args.days, SystemClock(), args.energy_ae, args.grow_energy)[0]
        print(
            f"{r['agents']:>5}  {r['energy_ae']:>9}  {r['seconds_per_day']:>11}  {r['events_per_day']:>10}  "
            f"{r['megabytes_per_day']:>7}  {r['thinkers_percent']:>10}  {r['service_percent']:>9}",
            flush=True,
        )


def _announce(path: Path, engine: Engine) -> None:
    fork = engine.manifest.fork
    print(f"run {path.name}")
    print(f"dunia {engine.manifest.world_id} dari {engine.manifest.parent_id}, event {fork.fork_event_id or 'hari 0'}")
    for key, (before, after) in fork.changes.items():
        print(f"{key}: {before} menjadi {after}")
    paid = "keputusan baru bisa ditagih" if engine.manifest.config.mode == "live" else "offline, 0 tagihan nyata"
    print(f"hari {fork.fork_day + 1} dan seterusnya dijalankan ulang, {paid}")


def _fork(args: argparse.Namespace) -> None:
    clock = SystemClock()
    origin = origin_from_run(find_run(args.runs_dir, args.run), args.day, clock)
    access = engine_access(args) if args.mode == "live" else None
    changes = _changes(args.set)
    if args.shock:
        changes["interventions"] = [_shock(text, args.author, args.stop_below) for text in args.shock]
    path, engine = create_fork(args.runs_dir, origin, changes, clock, access)
    _announce(path, engine)
    _advance(path, engine, args.until)


def _restore(args: argparse.Namespace) -> None:
    archive = read_archive(args.root, args.world)
    path, engine = create_fork(args.runs_dir, origin_from_archive(archive, args.day), {}, SystemClock())
    _announce(path, engine)
    _advance(path, engine, args.until)


def _pair(args: argparse.Namespace) -> None:
    clock = SystemClock()
    paths = [find_run(args.runs_dir, name) for name in (args.run, args.other)]
    for path in paths:
        open_laboratory(path, clock, "pair").close()
    channel = Channel(args.runs_dir / f"kanal-{'--'.join(sorted(p.name for p in paths))}.sqlite")
    engines: list[Engine] = []
    try:
        for path in paths:
            engines.append(reopen(path, clock))
        run_pair(*engines, channel, args.day)
        for row in channel.letters():
            when = f"hari {row['delivered_day']}" if row["delivered_day"] else row["reason"] or "menunggu"
            print(f"{row['message_id']}  {row['status']}  {when}")
        for path, engine in zip(paths, engines):
            print(f"{path.name}: hari {engine.state.day}, skor {engine.state.score}")
    finally:
        channel.close()
        for engine in engines:
            engine.close()


def _chronicle(args: argparse.Namespace) -> None:
    if args.action == "write":
        head = write_chronicle(find_run(args.runs_dir, args.run), args.root, SystemClock())
        print(f"{head.world_id}: {len(head.eras)} catatan di {args.root}")
        return
    names = [args.world] if args.world else worlds(args.root)
    if not names:
        raise LookupError(f"belum ada sejarah di {args.root}")
    for name in names:
        archive = read_archive(args.root, name)
        print(f"{name}: cocok, {len(archive.events)} event sampai hari {archive.latest.day}, {check_link(args.root, archive)}")


def _advance(path: Path, engine: Engine, day: int | None) -> None:
    try:
        status = STATUS_TEXT[engine.run_until(day)]
    except KeyboardInterrupt:
        status = "dihentikan operator"
    _finish(path, engine, status)


def _standing(path: Path, store: RunStore) -> dict[str, dict[str, Any]] | None:
    manifest = store.manifest()
    book = LIVE_LEDGER if manifest.config.mode == "live" else path / LEDGER_NAME
    return read_standing(book, manifest.run_id)


def _finish_natural(path: Path, engine: Engine, status: str) -> None:
    state = engine.state
    print(f"hari {state.day}/{state.horizon} · {status} · {state.log_seq} event · mode {engine.manifest.config.mode}")
    try:
        report = natural_report(engine.store, _standing(path, engine.store))
        write_natural(path, report)
        whole = report["summary"]["everyone"]
        print(
            f"catatan status {whole['days']} · kesempatan {whole['opportunities']} · keputusan sah {whole['valid_decisions']} · "
            f"tertunda {whole['budget_denied']['count']}"
        )
    except OSError as error:
        print(f"laporan gagal ditulis ({error}), dunia tetap tersimpan")
    if engine.observer_error:
        print(f"pengamat sempat gagal pada {engine.observer_error}, dunia tidak terpengaruh")
    engine.close()


def _finish(path: Path, engine: Engine, status: str) -> None:
    if engine.manifest.world_kind == NATURAL:
        _finish_natural(path, engine, status)
        return
    summary = export(path, engine.store, _standing(path, engine.store))["summary"]
    print(
        f"hari {engine.state.day}/{engine.state.horizon} · {status} · {engine.state.log_seq} event · "
        f"mode {engine.manifest.config.mode}"
    )
    print(f"skor {summary['score']}/{summary['max_score']} · kekurangan {summary['shortage_count']}")
    engine.close()


def _models() -> None:
    settings = load_settings()
    print(f"  {'model':<37}{'masuk':>7}{'keluar':>8}{'reservasi':>12}  reasoning     catatan")
    lab = None
    for price in load_catalog().values():
        if price.lab != lab:
            lab = price.lab
            print(f"\n{lab}")
        chosen = "→" if price.model_id == settings.model else " "
        notes = ["ZDR" if price.zero_retention else "kapasitas gabungan"]
        if price.refusals_removed:
            notes.append("tanpa penolakan")
        print(
            f"{chosen} {price.model_id:<37}{price.input_per_mtok:>7}{price.output_per_mtok:>8}"
            f"{max_cost_ae(price, SAMPLE_LIMITS):>10} Æ  {REASONING_TEXT[price.reasoning_can_be_off]:<14}{', '.join(notes)}"
        )
    print("\nHarga CosmosIn dalam USD per 1 juta token, diperiksa 2026-12-24.")
    print("Reservasi dihitung untuk 1.000 token masuk + 250 keluar.")
    print(f"{API_KEY_NAME}  {'terisi' if settings.api_key else 'kosong'}")
    cap = "belum ditetapkan" if settings.cycle_cap_usd is None else f"${settings.cycle_cap_usd}"
    print(f"batas siklus {cap} · batas run ${settings.run_cap_usd} atau {settings.run_cap_calls} panggilan")
    missing = settings.missing_for_live()
    print(f"belum siap live: {', '.join(missing)}" if missing else "pengaturan live lengkap")


def _preflight(args: argparse.Namespace) -> int:
    access = live_access_for(args.runs_dir)
    price = access.settings.price
    if price is None or (access.settings.pupuk_key if access.settings.uses_pupuk else access.settings.api_key) is None:
        raise ValueError(f"belum siap: {', '.join(access.settings.missing_for_live())}")
    verify_price(access.client, price)
    if access.settings.uses_pupuk:
        print(f"{price.model_id} tersedia di Pupuk. Harga tidak diumumkan, jadi dicocokkan pada setiap jawaban")
        print(f"batas token {access.settings.token_cap or 'belum ditetapkan'}")
        return _after_preflight(access, args)
    print(f"harga {price.model_id} cocok dengan katalog")
    info = account(access.client)
    print(f"key diterima, jenis {info['key_type']} · saldo ${info['balance_usd']}")
    limit = info["spend_limit"]
    if limit:
        print(f"spend limit ${limit['amount']} per {limit['period']}, sisa ${limit['remaining']}")
    else:
        print("PERINGATAN: key ini belum punya spend limit")
    return _after_preflight(access, args)


def _after_preflight(access: LiveAccess, args: argparse.Namespace) -> int:
    missing = access.settings.missing_for_live()
    if not args.keep:
        print(f"belum siap live: {', '.join(missing)}" if missing else "siap live")
        return 0
    return _keep_outlook(access, args)


def _keep_outlook(access: LiveAccess, args: argparse.Namespace) -> int:
    settings, found = access.settings, outlook(access, args.runs_dir, args.name, SystemClock())
    profile, stop = found.profile, settings.stop_at
    print(
        f"profil keep: {profile.minutes} menit per hari simulasi, {profile.days_per_cycle} hari simulasi per siklus, "
        f"paling banyak {profile.days_per_cycle * 10} panggilan"
    )
    print(f"varian dunia baru: {settings.variant} ({VARIANTS[settings.variant]})")
    print(f"konfigurasi    {'SALAH' if found.wrong else 'sah'}")
    print(f"izin membayar  {'nyala' if settings.live else 'mati'}")
    passed = stop and SystemClock().utcnow() >= stop
    print(f"jadwal         {f'berhenti {utc(stop)}' + (', sudah lewat' if passed else '') if stop else 'tanpa batas'}")
    for label, lines in (("SALAH", found.wrong), ("TERTAHAN", found.held), ("catatan", found.notes)):
        for line in lines:
            print(f"  {label}: {line}")
    if found.wrong:
        print("kesimpulan     perbaiki pengaturan dulu")
        return 1
    if found.held:
        print("kesimpulan     pengaturan sah, tetapi penjaga akan menunggu")
        return HELD
    print(f"kesimpulan     {args.name} siap dijalankan" if args.name else "kesimpulan     pengaturan siap, sebut --name untuk memeriksa satu dunia")
    return 0


def _reconcile(args: argparse.Namespace) -> None:
    if args.request_id and not args.decision:
        raise ValueError("--request-id butuh --decision")
    if not LIVE_LEDGER.is_file():
        print("belum ada ledger biaya nyata")
        return
    access = live_access()
    ledger = Ledger(LIVE_LEDGER, "live")
    try:
        held = [a for a in ledger.statement()["attempts"] if a["status"] == "unknown"]
        if args.decision:
            held = [a for a in held if a["decision_id"] == args.decision]
            if args.request_id and len(held) != 1:
                raise LookupError(f"{len(held)} attempt tertahan untuk {args.decision}, harus tepat satu")
        if args.not_billed:
            if not args.decision or len(held) != 1:
                raise LookupError("--not-billed butuh --decision yang menunjuk tepat satu biaya tertahan")
            ledger.release(held[0]["attempt_id"], args.not_billed)
            print(f"{held[0]['decision_id']}  dana dilepas, bukti: {args.not_billed}")
            return
        for a in held:
            cost = reconcile(access, ledger, a["attempt_id"], args.request_id)
            print(f"{a['decision_id']}  {'belum ditemukan, dana tetap ditahan' if cost is None else f'{cost} Æ final'}")
        if not held:
            print("tidak ada biaya yang tertahan")
    finally:
        ledger.close()


def _switch(args: argparse.Namespace) -> None:
    ledger = Ledger(LIVE_LEDGER, "live")
    try:
        if args.command == "stop-paid":
            ledger.stop_paid(args.reason)
        else:
            for anomaly in ledger.statement()["anomalies"]:
                if args.note and anomaly["resolution"] is None:
                    ledger.resolve_anomaly(anomaly["anomaly_id"], args.note)
            ledger.allow_paid()
        print(f"pengiriman berbayar: {'berhenti, ' + ledger.stop_reason if ledger.stop_reason else 'diizinkan'}")
    finally:
        ledger.close()


def _billing(args: argparse.Namespace) -> None:
    live = args.live
    if not live:
        run = find_run(args.runs_dir, args.run)
        store = open_store(run, SystemClock())
        live = store.manifest().config.mode == "live"
        store.close()
    path = LIVE_LEDGER if live else run / LEDGER_NAME
    if not path.is_file():
        print("belum ada ledger biaya nyata, 0 Æ terpakai" if live else "run ini dibuat sebelum ledger tersedia")
        return
    ledger = Ledger(path, "live" if live else "fixture")
    try:
        print(render_statement(ledger.statement(), ledger.audit(), args.invoice_usd))
    finally:
        ledger.close()


def _existing(args: argparse.Namespace) -> None:
    path = find_run(args.runs_dir, args.run)
    clock = SystemClock()
    store = open_store(path, clock)
    if args.command == "pause":
        store.paused = True
        store.close()
        print(f"jeda diminta untuk {path.name}")
        return
    natural = store.manifest().world_kind == NATURAL
    if args.command == "report":
        if (args.agent is None) != (args.day is None):
            raise ValueError("--agent dan --day dipakai bersama")
        if natural:
            manifest, standing = store.manifest(), _standing(path, store)
            if args.agent:
                print(render_day(manifest, store.events(), args.agent, args.day, standing))
            else:
                report = natural_report(store, standing)
                write_natural(path, report)
                print(render_summary_natural(report["summary"]))
            store.close()
            return
        if args.agent:
            manifest = store.manifest()
            agent_id, standing = find_agent(manifest, args.agent), _standing(path, store)
            print(render_case(manifest, store.events(), agent_id, args.day, fork_opening(store), standing))
        else:
            print(render_summary(export(path, store, _standing(path, store))))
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
    live = store.manifest().config.mode == "live"
    if args.command == "resume":
        store.paused = False
    kept = natural and store.manifest().config.refill
    store.close()
    if kept and args.command == "resume":
        print(f"jeda {path.name} dilepas, hari berikutnya dijalankan oleh keep")
        return
    if kept:
        raise ValueError(f"{path.name} dijalankan oleh keep, perintah {args.command} tidak berlaku")
    observer = daily_observer(path) if natural else None
    engine = reopen(path, clock, engine_access(args) if live else None, observer)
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
        if args.command == "run":
            _run(args)
        elif args.command == "models":
            _models()
        elif args.command == "experiment":
            _experiment(args)
        elif args.command == "compare-hiring":
            _compare_hiring(args)
        elif args.command == "skill":
            _skill(args)
        elif args.command == "senate":
            clock = SystemClock()
            seeds = [int(seed) for seed in args.seeds.split(",")]
            path, _ = create_assembly_design(args.root, args.scenarios.split(","), seeds, clock)
            run_assembly(path, clock, lambda line: print(line, flush=True))
            print(f"hasil: {path / 'decision.md'}")
        elif args.command == "laws":
            print(laws_of(find_run(args.runs_dir, args.run), SystemClock()))
        elif args.command == "fork":
            _fork(args)
        elif args.command == "restore":
            _restore(args)
        elif args.command == "chronicle":
            _chronicle(args)
        elif args.command == "compare":
            paths = [find_run(args.runs_dir, name) for name in (args.run, args.other)]
            print(render_comparison(compare_worlds(*paths, SystemClock())))
        elif args.command == "pair":
            _pair(args)
        elif args.command == "contact":
            clock = SystemClock()
            path, _ = create_contact_design(args.root, [int(seed) for seed in args.seeds.split(",")], clock)
            run_contact(path, clock, lambda line: print(line, flush=True))
            print(f"hasil: {path / 'decision.md'}")
        elif args.command == "endurance":
            clock = SystemClock()
            path, _ = create_endurance_design(args.root, [int(seed) for seed in args.seeds.split(",")], clock)
            run_endurance(path, clock, lambda line: print(line, flush=True))
            print(f"hasil: {path / 'decision.md'}")
        elif args.command == "natural-checks":
            fixture = load_natural_fixture(args.fixtures)
            found = check_bias(NaturalConfig(seed=args.seed, days=args.days), fixture, SystemClock())
            args.to.mkdir(parents=True, exist_ok=True)
            (args.to / "bias_checks.md").write_text(render_bias(found, fixture), encoding="utf-8", newline="\n")
            changed = [name for name, r in found["same"].items() if r["differences"]]
            print(f"pengamat {'MENGUBAH dunia pada ' + ', '.join(changed) if changed else 'tidak mengubah dunia'}")
            print(f"hasil: {args.to / 'bias_checks.md'}")
        elif args.command == "keep":
            _keep(args)
        elif args.command == "files":
            _files(args)
        elif args.command == "estimate":
            _estimate(args)
        elif args.command == "load-test":
            _load_test(args)
        elif args.command == "backup":
            index = create_backup(args.to, args.runs_dir, LIVE_LEDGER, SystemClock())
            print(f"{len(index.files)} berkas disalin ke {args.to}, .env tidak ikut")
        elif args.command == "restore-backup":
            _restore_backup(args)
        elif args.command == "check":
            _check()
        elif args.command == "gateway":
            _gateway()
        elif args.command == "timelines":
            clock = SystemClock()
            seeds = [int(seed) for seed in args.seeds.split(",")]
            path, _ = create_timeline_design(args.root, args.scenarios.split(","), seeds, clock)
            run_timelines(path, clock, lambda line: print(line, flush=True))
            print(f"hasil: {path / 'decision.md'}")
        elif args.command == "selfhood":
            _selfhood(args)
        elif args.command == "lineage":
            clock = SystemClock()
            path, _ = create_lineage_design(args.root, [int(seed) for seed in args.seeds.split(",")], clock)
            run_lineage(path, clock, lambda line: print(line, flush=True))
            print(f"hasil: {path / 'decision.md'}")
        elif args.command == "family":
            store = open_laboratory(find_run(args.runs_dir, args.run), SystemClock(), "family")
            print(render_family(store.checkpoint()))
            store.close()
        elif args.command == "stories":
            store = open_laboratory(find_run(args.runs_dir, args.run), SystemClock(), "stories")
            print(render_stories(store.manifest(), store.events()))
            store.close()
        elif args.command == "contracts":
            print(list_contracts(find_run(args.runs_dir, args.run), SystemClock(), args.id))
        elif args.command == "trial":
            _trial(args)
        elif args.command == "preflight":
            return _preflight(args)
        elif args.command == "reconcile":
            _reconcile(args)
        elif args.command == "billing":
            _billing(args)
        elif args.command in ("stop-paid", "allow-paid"):
            _switch(args)
        else:
            _existing(args)
    except FAILURES as error:
        print(f"gagal: {error}", file=sys.stderr)
        return 1
    return 0
