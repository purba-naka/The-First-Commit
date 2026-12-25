from __future__ import annotations

import csv
from collections.abc import Callable
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from statistics import median
from typing import Any, Literal

from .aether import Ledger
from .chronos import LEDGER_NAME
from .clock import Clock
from .live import LiveAccess, reconcile
from .models import RunConfig, RunManifest, Strict
from .prompts import PROMPT_VERSION
from .report import build_report
from .rng import SplitMix64
from .runs import DB_NAME, create_run, export, open_store, reopen
from .scenario import load_scenario

Group = Literal["A", "B", "C"]
GROUP_TEXT = {"A": "aturan tetap", "B": "bertanya tiap hari", "C": "rencana sampai 7 hari"}
STRATEGY = {"A": None, "B": "daily", "C": "planned"}
TECHNICAL = frozenset({"rate_limited", "unavailable", "unknown"})
MIN_SAVING_PERCENT = 25
MAX_SCORE_DROP = 6
MAX_TECHNICAL_PERCENT = 10


class ExperimentStopped(RuntimeError):
    pass


class Arm(Strict):
    scenario: str
    seed: int
    group: Group

    @property
    def name(self) -> str:
        return f"{self.scenario}-s{self.seed}-{self.group}"


class Design(Strict):
    experiment_id: str
    created_at: str
    mode: Literal["fixture", "live"]
    model_id: str | None
    prompt_version: str | None
    run_cap_ae: int
    max_calls_per_run: int | None
    total_cap_ae: int
    min_saving_percent: int = MIN_SAVING_PERCENT
    max_score_drop: int = MAX_SCORE_DROP
    order: list[Arm]

    def run_id(self, arm: Arm) -> str:
        return f"{self.experiment_id}-{arm.name}"


def create_design(
    root: Path,
    scenarios: list[str],
    seeds: list[int],
    clock: Clock,
    run_cap_ae: int,
    total_cap_ae: int,
    max_calls: int | None = None,
    model_id: str | None = None,
) -> tuple[Path, Design]:
    for name in scenarios:
        load_scenario(name)
    now = clock.utcnow()
    live = model_id is not None
    experiment_id = f"exp-{now:%Y%m%dT%H%M%S}-{'live' if live else 'fixture'}"
    arms = [Arm(scenario=s, seed=seed, group=g) for s in scenarios for seed in seeds for g in STRATEGY]
    design = Design(
        experiment_id=experiment_id,
        created_at=now.isoformat(),
        mode="live" if live else "fixture",
        model_id=model_id,
        prompt_version=PROMPT_VERSION if live else None,
        run_cap_ae=run_cap_ae,
        max_calls_per_run=max_calls,
        total_cap_ae=total_cap_ae,
        order=SplitMix64.from_seed(seeds[0], experiment_id).shuffled(arms),
    )
    path = root / experiment_id
    path.mkdir(parents=True)
    (path / "experiment.json").write_text(design.model_dump_json(indent=2) + "\n", encoding="utf-8", newline="\n")
    return path, design


def load_design(path: Path) -> Design:
    return Design.model_validate_json((path / "experiment.json").read_text(encoding="utf-8"))


def _config(design: Design, arm: Arm) -> RunConfig:
    scenario = load_scenario(arm.scenario)
    asks = arm.group != "A"
    live = asks and design.mode == "live"
    return RunConfig(
        seed=arm.seed,
        days=scenario.days,
        strategy=STRATEGY[arm.group],
        mode="live" if live else "fixture",
        model_id=design.model_id if live else None,
        prompt_version=design.prompt_version if live else None,
        api_agents=[h.agent_id for h in scenario.households] if live else [],
        fixture_policy="planner" if asks and not live else None,
        energy_ae=design.run_cap_ae,
    )


def _attempts(run: Path, manifest: RunManifest, access: LiveAccess | None, clock: Clock) -> list[dict[str, Any]]:
    live = manifest.config.mode == "live"
    path = access.ledger_path if live else run / LEDGER_NAME
    ledger = Ledger(path, "live" if live else "fixture", clock)
    try:
        return [a for a in ledger.statement()["attempts"] if a["run_id"] == manifest.run_id]
    finally:
        ledger.close()


def measure(design: Design, arm: Arm, run: Path, access: LiveAccess | None, clock: Clock) -> dict[str, Any]:
    store = open_store(run, clock)
    try:
        manifest, events = store.manifest(), store.events()
    finally:
        store.close()
    report = build_report(manifest, events)
    summary = report["summary"]
    asked = [e.payload for e in events if e.kind == "decision_made" and e.payload["source"] != "rule"]
    outcomes = [d["outcome"] for d in asked]
    attempts = [a for a in _attempts(run, manifest, access, clock) if a["status"] != "released"]
    fallback_plans = {
        e.payload["plan"]["plan_id"]
        for e in events
        if e.kind == "decision_made" and e.payload["plan"]["origin"] == "fallback"
    }
    held = sum(a["reserved_ae"] for a in attempts if a["actual_ae"] is None)
    first, recovered = summary["first_shortage_day"], summary["recovered_on_day"]
    if first is None:
        recovery = "tanpa kekurangan"
    else:
        recovery = "belum pulih" if recovered is None else recovered - first
    return {
        "scenario": arm.scenario,
        "seed": arm.seed,
        "group": arm.group,
        "source": manifest.config.mode if arm.group != "A" else "aturan",
        "score": summary["score"],
        "max_score": summary["max_score"],
        "worst_household": summary["worst_households"]["days_met"],
        "household_days": " ".join(str(a["days_met"]) for a in sorted(report["agents"], key=lambda a: a["agent_id"])),
        "days_to_recover": recovery,
        "cost_ae": sum(a["actual_ae"] or 0 for a in attempts),
        "held_ae": held,
        "calls": len(attempts),
        "refused": outcomes.count("refused"),
        "filtered": outcomes.count("filtered"),
        "local_blocks": outcomes.count("local_block"),
        "invalid": outcomes.count("invalid"),
        "technical_failures": sum(o in TECHNICAL for o in outcomes),
        "delayed": outcomes.count("budget_denied"),
        "replaced_decisions": sum(o != "ok" for o in outcomes),
        "decisions_requested": len(asked),
        "fallback_plans": len(fallback_plans),
        "run_id": manifest.run_id,
    }


def is_complete(run: Path, clock: Clock) -> bool:
    if not (run / DB_NAME).is_file():
        return False
    store = open_store(run, clock)
    try:
        return not store.checkpoint().queue
    except LookupError:
        return False
    finally:
        store.close()


def is_started(run: Path, clock: Clock) -> bool:
    if not (run / DB_NAME).is_file():
        return False
    store = open_store(run, clock)
    try:
        store.manifest()
        return True
    except LookupError:
        return False
    finally:
        store.close()


def _arm_access(design: Design, access: LiveAccess | None) -> LiveAccess | None:
    if access is None:
        return None
    if access.settings.model != design.model_id:
        raise ExperimentStopped(f"eksperimen memakai {design.model_id}, .env memilih {access.settings.model}")
    limits = {
        "run_cap_usd": Decimal(design.run_cap_ae) / 1_000_000,
        "run_cap_calls": design.max_calls_per_run or access.settings.run_cap_calls,
    }
    return replace(access, settings=access.settings.model_copy(update=limits), pool="research")


def settle_held(run_id: str, access: LiveAccess, clock: Clock) -> str | None:
    ledger = Ledger(access.ledger_path, "live", clock)
    try:
        for a in ledger.statement()["attempts"]:
            if a["run_id"] == run_id and a["status"] == "unknown":
                reconcile(access, ledger, a["attempt_id"])
        return ledger.stop_reason
    finally:
        ledger.close()


def run_experiment(
    path: Path, clock: Clock, access: LiveAccess | None = None, log: Callable[[str], None] = print
) -> list[dict[str, Any]]:
    design = load_design(path)
    if design.mode == "live" and access is None:
        raise ExperimentStopped("eksperimen live butuh akses live")
    access = _arm_access(design, access)
    runs = path / "runs"
    rows: list[dict[str, Any]] = []
    for index, arm in enumerate(design.order, 1):
        run = runs / design.run_id(arm)
        config = _config(design, arm)
        live = config.mode == "live"
        fresh = not is_complete(run, clock)
        stopped = None
        if fresh:
            spent = sum(row["cost_ae"] + row["held_ae"] for row in rows if row["source"] == "live")
            if live and spent + design.run_cap_ae > design.total_cap_ae:
                raise ExperimentStopped(f"batas eksperimen {design.total_cap_ae} Æ hampir tercapai, terpakai {spent} Æ")
            if is_started(run, clock):
                engine = reopen(run, clock, access)
            else:
                scenario = load_scenario(arm.scenario)
                _, engine = create_run(runs, scenario, config, [], clock, access, design.run_id(arm))
            try:
                engine.run_until()
                export(run, engine.store)
            finally:
                engine.close()
            if live:
                stopped = settle_held(design.run_id(arm), access, clock)
        row = measure(design, arm, run, access, clock)
        rows.append(row)
        log(
            f"{index:>3}/{len(design.order)}  {arm.name:<28} skor {row['score']}  terburuk {row['worst_household']}  "
            f"{row['calls']} panggilan  {row['cost_ae']} Æ"
        )
        if stopped:
            raise ExperimentStopped(f"pengiriman berhenti: {stopped}")
        if live and fresh and row["technical_failures"] * 100 > MAX_TECHNICAL_PERCENT * max(1, row["calls"]):
            raise ExperimentStopped(f"{row['technical_failures']} gangguan teknis di {arm.name}, periksa provider")
    write_results(path, design, rows)
    return rows


def _order(row: dict[str, Any]) -> tuple:
    return row["scenario"], row["seed"], row["group"]


def write_results(path: Path, design: Design, rows: list[dict[str, Any]]) -> None:
    rows = sorted(rows, key=_order)
    with (path / "comparisons.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    (path / "decision.md").write_text(render_decision(design, rows), encoding="utf-8", newline="\n")


def paired(rows: list[dict[str, Any]], scenario: str) -> list[dict[str, Any]]:
    table = {(r["seed"], r["group"]): r for r in rows if r["scenario"] == scenario}
    pairs = []
    for seed in sorted({seed for seed, _ in table}):
        b, c = table[seed, "B"], table[seed, "C"]
        pairs.append(
            {
                "seed": seed,
                "saving_percent": None if b["cost_ae"] == 0 else 100 * (b["cost_ae"] - c["cost_ae"]) / b["cost_ae"],
                "score_change": c["score"] - b["score"],
                "worst_change": c["worst_household"] - b["worst_household"],
                "both_capped": b["delayed"] > 0 and c["delayed"] > 0,
            }
        )
    return pairs


def supports(design: Design, pair: dict[str, Any]) -> bool:
    return (
        pair["saving_percent"] is not None
        and pair["saving_percent"] >= design.min_saving_percent
        and pair["score_change"] >= -design.max_score_drop
        and pair["worst_change"] >= 0
    )


def verdict(design: Design, pairs: list[dict[str, Any]]) -> str:
    if any(p["saving_percent"] is None for p in pairs):
        return "tidak terdefinisi, B tidak berbiaya"
    if all(p["both_capped"] for p in pairs):
        return "B dan C sama-sama mentok anggaran, bandingkan skor pada biaya tetap"
    middle = {name: median(p[name] for p in pairs) for name in ("saving_percent", "score_change", "worst_change")}
    return "didukung untuk sampel ini" if supports(design, middle) else "tidak didukung"


def _spread(values: list[float], digits: int = 0) -> str:
    return f"{median(values):.{digits}f} ({min(values):.{digits}f} sampai {max(values):.{digits}f})"


def _next_step(groups: dict[str, list[dict[str, Any]]]) -> str:
    scores = {g: median(r["score"] for r in rows) for g, rows in groups.items()}
    best = max(scores["B"], scores["C"])
    if scores["A"] >= best:
        return "Pertahankan aturan untuk skenario ini. Tidak ada kelompok LLM dengan median skor di atas aturan tetap."
    if scores["C"] >= scores["B"]:
        return "Lanjutkan dengan C. Skornya di atas aturan tetap dan tidak di bawah B."
    return "Perbaiki C sebelum dipakai. B memperoleh median skor tertinggi."


def _households(groups: dict[str, list[dict[str, Any]]]) -> list[str]:
    if not all("household_days" in r for rows in groups.values() for r in rows):
        return []
    spread = {g: [sorted(map(int, r["household_days"].split())) for r in rows] for g, rows in groups.items()}
    lines = [
        "",
        "| Kelompok | Hari terpenuhi per warga (median, terendah sampai tertinggi) | Rumah di bawah terburuk A pada seed sama |",
        "|---|---|---:|",
    ]
    worst = {r["seed"]: r["worst_household"] for r in groups["A"]}
    for g, homes in spread.items():
        below = sum(day < worst[r["seed"]] for r, days in zip(groups[g], homes) for day in days)
        lines.append(f"| {g} | {_spread([day for days in homes for day in days])} | {below} dari {sum(map(len, homes))} |")
    return lines


def render_decision(design: Design, rows: list[dict[str, Any]]) -> str:
    label = f"live, {design.model_id}, prompt {design.prompt_version}" if design.mode == "live" else "fixture"
    lines = [
        f"# Eksperimen {design.experiment_id}",
        "",
        f"**Sumber keputusan** — {label}. Rancangan dan ambang disimpan di `experiment.json` sebelum run pertama.",
        "",
        f"**Hipotesis** — C menghemat minimal {design.min_saving_percent}% biaya dibanding B, skor turun paling banyak "
        f"{design.max_score_drop} dari 300, dan rumah terburuk tidak memburuk.",
        "",
    ]
    if design.mode == "fixture":
        lines += ["Hasil fixture hanya menguji mesin eksperimen. Jangan menyimpulkan mutu model dari angka ini.", ""]
    for scenario in sorted({r["scenario"] for r in rows}):
        mine = [r for r in rows if r["scenario"] == scenario]
        groups = {g: [r for r in mine if r["group"] == g] for g in STRATEGY}
        pairs = paired(rows, scenario)
        conclusion = verdict(design, pairs)
        lines += [
            f"## {scenario}",
            "",
            "Angka adalah median (terendah sampai tertinggi) antar seed.",
            "",
            "| Kelompok | Skor dari 300 | Rumah terburuk | Biaya Æ | Panggilan | Diganti cadangan |",
            "|---|---|---|---|---|---|",
        ]
        for g, members in groups.items():
            asked = sum(r["decisions_requested"] for r in members)
            replaced = f"{sum(r['replaced_decisions'] for r in members)}/{asked}" if asked else "N/A"
            cells = [_spread([r[k] for r in members]) for k in ("score", "worst_household", "cost_ae", "calls")]
            lines.append(f"| {g} · {GROUP_TEXT[g]} | {' | '.join(cells)} | {replaced} |")
        lines += _households(groups)
        lines += [
            "",
            "| Seed | Penghematan C | Selisih skor C − B | Selisih rumah terburuk | Memenuhi hipotesis |",
            "|---|---:|---:|---:|---|",
        ]
        for p in pairs:
            saving = "tidak terdefinisi" if p["saving_percent"] is None else f"{p['saving_percent']:.1f}%"
            met = "ya" if supports(design, p) else "tidak"
            lines.append(f"| {p['seed']} | {saving} | {p['score_change']:+d} | {p['worst_change']:+d} | {met} |")
        asking = groups["B"] + groups["C"]
        sent = sum(r["calls"] for r in asking)
        blocked = sum(r["refused"] + r["filtered"] for r in asking)
        lines += [
            "",
            f"**Putusan hipotesis** — {conclusion[0].upper()}{conclusion[1:]}.",
            "",
            f"**Keputusan lanjut** — {_next_step(groups)}",
            "",
            f"**Kualitas jawaban** — Ditolak atau terfilter {f'{blocked}/{sent}' if sent else 'N/A'}, "
            f"blokir lokal {sum(r['local_blocks'] for r in asking)}, "
            f"tidak sah {sum(r['invalid'] for r in asking)}, "
            f"gangguan teknis {sum(r['technical_failures'] for r in asking)}, "
            f"tertunda karena anggaran {sum(r['delayed'] for r in asking)}.",
            "",
        ]
    total = sum(r["cost_ae"] for r in rows)
    held = sum(r["held_ae"] for r in rows)
    lines += [
        f"**Total biaya** — {total} Æ final dan {held} Æ tertahan"
        + (f", setara ${total / 1_000_000:.6f}." if design.mode == "live" else ", semuanya sintetis."),
        "",
        "Lima seed adalah eksplorasi, bukan bukti statistik.",
        "",
    ]
    return "\n".join(lines)
