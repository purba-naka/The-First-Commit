from __future__ import annotations

import csv
from collections import Counter
from collections.abc import Callable
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from statistics import mean, median
from typing import Any, Literal

from .chronos import LEDGER_NAME
from .clock import Clock
from .costs import at_decision, current, read_standing
from .experiment import MAX_TECHNICAL_PERCENT, TECHNICAL, ExperimentStopped, is_complete, is_started, settle_held
from .live import LiveAccess
from .models import Event, RunConfig, RunManifest, Strict
from .prompts import PORTRAIT_PROMPT
from .report import build_report
from .rng import SplitMix64
from .runs import create_run, export, open_store, reopen
from .scenario import load_scenario

GROUPS = ("tanpa", "jati_diri")
GROUP_TEXT = {"tanpa": "tanpa jati diri", "jati_diri": "menulis jati diri"}
DECISION_PROMPT = "pasar-id-4"
MAX_SCORE_DROP = 6
MIN_VARIETY_PERCENT = 10


class SelfhoodDesign(Strict):
    experiment_id: str
    created_at: str
    mode: Literal["fixture", "live"]
    model_id: str | None
    scenario: str
    seeds: list[int]
    decision_prompt: str = DECISION_PROMPT
    portrait_prompt: str = PORTRAIT_PROMPT
    run_cap_ae: int
    max_calls_per_run: int
    total_cap_ae: int
    max_score_drop: int = MAX_SCORE_DROP
    min_variety_percent: int = MIN_VARIETY_PERCENT
    order: list[tuple[int, str]]

    def run_id(self, seed: int, group: str) -> str:
        return f"{self.experiment_id}-s{seed}-{group}"


def create_selfhood_design(
    root: Path,
    seeds: list[int],
    clock: Clock,
    run_cap_ae: int,
    max_calls: int,
    total_cap_ae: int,
    model_id: str | None = None,
    scenario: str = "pasar_fajar_ketat",
) -> tuple[Path, SelfhoodDesign]:
    load_scenario(scenario)
    now, mode = clock.utcnow(), "live" if model_id else "fixture"
    experiment_id = f"jati-{now:%Y%m%dT%H%M%S}-{mode}"
    arms = [(seed, group) for seed in seeds for group in GROUPS]
    design = SelfhoodDesign(
        experiment_id=experiment_id,
        created_at=now.isoformat(),
        mode=mode,
        model_id=model_id,
        scenario=scenario,
        seeds=seeds,
        run_cap_ae=run_cap_ae,
        max_calls_per_run=max_calls,
        total_cap_ae=total_cap_ae,
        order=SplitMix64.from_seed(seeds[0], experiment_id).shuffled(arms),
    )
    path = root / experiment_id
    path.mkdir(parents=True)
    (path / "experiment.json").write_text(design.model_dump_json(indent=2) + "\n", encoding="utf-8", newline="\n")
    return path, design


def load_selfhood(path: Path) -> SelfhoodDesign:
    return SelfhoodDesign.model_validate_json((path / "experiment.json").read_text(encoding="utf-8"))


def _config(design: SelfhoodDesign, seed: int, group: str) -> RunConfig:
    scenario, live = load_scenario(design.scenario), design.mode == "live"
    return RunConfig(
        seed=seed,
        days=scenario.days,
        strategy="planned",
        portraits=group == "jati_diri",
        mode="live" if live else "fixture",
        model_id=design.model_id if live else None,
        prompt_version=design.decision_prompt if live else None,
        api_agents=[h.agent_id for h in scenario.households] if live else [],
        fixture_policy=None if live else "planner",
        energy_ae=design.run_cap_ae,
    )


def _shape(plan: dict[str, Any]) -> tuple:
    sell, buy = plan["sell"] or {}, plan["buy"] or {}
    return (
        sell.get("qty_per_day"),
        sell.get("price"),
        sell.get("keep"),
        buy.get("qty_per_day"),
        buy.get("price"),
        plan["valid_days"],
    )


def variety(shapes: list[tuple]) -> float:
    if not shapes:
        return 0.0
    counts, total = Counter(shapes), len(shapes)
    return round(100 * (1 - sum((n / total) ** 2 for n in counts.values())), 1)


def measure_selfhood(
    manifest: RunManifest, events: list[Event], group: str, standing: dict[str, dict[str, Any]] | None = None
) -> dict[str, Any]:
    cost = current(standing) if standing is not None else at_decision(events)
    report = build_report(manifest, events)["summary"]
    window = manifest.scenario.supply_windows[0]
    asked = [e.payload for e in events if e.kind == "decision_made" and e.payload["source"] != "rule"]
    new = [p["plan"] for p in asked if p["applied_action"] == "set_plan"]
    bids = [p["buy"] for p in new if p["buy"]]
    portraits = [e.payload for e in events if e.kind == "portrait_written"]
    attempts = [e.payload for e in events if e.kind == "attempt_recorded"]
    outcomes = [p["outcome"] for p in [*asked, *portraits]]
    return {
        "seed": manifest.config.seed,
        "group": group,
        "score": report["score"],
        "worst_household": report["worst_households"]["days_met"],
        "crisis_days_met": sum(
            e.payload["met"] for e in events if e.kind == "consumed" and window.from_day <= e.day <= window.to_day
        ),
        "plan_variety": variety([_shape(p) for p in new]),
        "mean_bid": round(mean(b["price"] for b in bids), 2) if bids else None,
        "mean_buy": round(mean(b["qty_per_day"] for b in bids), 2) if bids else None,
        "keep_plan_percent": round(100 * sum(p["applied_action"] == "keep_plan" for p in asked) / max(1, len(asked))),
        "portraits": sum(p["text"] is not None for p in portraits),
        "calls": len(attempts),
        "blocked": sum(o in ("refused", "filtered") for o in outcomes),
        "invalid": outcomes.count("invalid"),
        "technical_failures": sum(o in TECHNICAL for o in outcomes),
        "delayed": outcomes.count("budget_denied"),
        "cost_ae": cost["final_ae"],
        "held_ae": cost["held_ae"],
        "run_id": manifest.run_id,
    }


def run_selfhood(
    path: Path, clock: Clock, access: LiveAccess | None = None, log: Callable[[str], None] = print
) -> list[dict[str, Any]]:
    design = load_selfhood(path)
    live = design.mode == "live"
    if live:
        if access is None or access.settings.model != design.model_id:
            raise ExperimentStopped(f"eksperimen ini butuh akses live dengan model {design.model_id}")
        limits = {
            "run_cap_usd": Decimal(design.run_cap_ae) / 1_000_000,
            "run_cap_calls": design.max_calls_per_run,
        }
        access = replace(access, settings=access.settings.model_copy(update=limits), pool="research")
    rows, voices = [], []
    for index, (seed, group) in enumerate(design.order, 1):
        run_id = design.run_id(seed, group)
        run = path / "runs" / run_id
        fresh, stopped = not is_complete(run, clock), None
        if fresh:
            spent = sum(r["cost_ae"] + r["held_ae"] for r in rows)
            if live and spent + design.run_cap_ae > design.total_cap_ae:
                raise ExperimentStopped(f"batas eksperimen {design.total_cap_ae} Æ hampir tercapai, terpakai {spent} Æ")
            if is_started(run, clock):
                engine = reopen(run, clock, access)
            else:
                config = _config(design, seed, group)
                _, engine = create_run(
                    path / "runs", load_scenario(design.scenario), config, [], clock, access, run_id
                )
            try:
                engine.run_until()
                export(run, engine.store)
            finally:
                engine.close()
            if live:
                stopped = settle_held(run_id, access, clock)
        store = open_store(run, clock)
        try:
            manifest, events = store.manifest(), store.events()
        finally:
            store.close()
        book = access.ledger_path if live else run / LEDGER_NAME
        row = measure_selfhood(manifest, events, group, read_standing(book, run_id, clock))
        rows.append(row)
        names = {h.agent_id: h.name for h in manifest.scenario.households}
        voices += [
            {
                "seed": seed,
                "name": names[e.payload["agent_id"]],
                "day": e.day,
                "outcome": e.payload["outcome"],
                "text": e.payload["text"] or "",
            }
            for e in events
            if e.kind == "portrait_written"
        ]
        log(
            f"{index:>2}/{len(design.order)}  s{seed} {group:<10} skor {row['score']}  terburuk "
            f"{row['worst_household']}  ragam {row['plan_variety']}  {row['calls']} panggilan  {row['cost_ae']} Æ"
        )
        if stopped:
            raise ExperimentStopped(f"pengiriman berhenti: {stopped}")
        if live and fresh and row["technical_failures"] * 100 > MAX_TECHNICAL_PERCENT * max(1, row["calls"]):
            raise ExperimentStopped(f"{row['technical_failures']} gangguan teknis di {run_id}, periksa provider")
    rows.sort(key=lambda r: (r["seed"], GROUPS.index(r["group"])))
    voices.sort(key=lambda v: (v["seed"], v["name"], v["day"]))
    _write_csv(path / "comparisons.csv", rows)
    if voices:
        _write_csv(path / "portraits.csv", voices)
    (path / "decision.md").write_text(render_selfhood(design, rows, voices), encoding="utf-8", newline="\n")
    return rows


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def compare(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    table = {(r["seed"], r["group"]): r for r in rows}
    return [
        {
            "seed": seed,
            **{
                name: table[seed, "jati_diri"][name] - table[seed, "tanpa"][name]
                for name in ("score", "worst_household", "crisis_days_met", "plan_variety", "cost_ae")
            },
        }
        for seed in sorted({r["seed"] for r in rows})
    ]


def verdicts(design: SelfhoodDesign, pairs: list[dict[str, Any]]) -> dict[str, bool]:
    middle = {name: median(p[name] for p in pairs) for name in ("score", "worst_household", "plan_variety")}
    return {
        "aman": middle["score"] >= -design.max_score_drop and middle["worst_household"] >= 0,
        "berpengaruh": middle["plan_variety"] >= design.min_variety_percent,
    }


def conclusions(design: SelfhoodDesign, rows: list[dict[str, Any]]) -> dict[str, tuple[str, str]]:
    pairs = compare(rows)
    result = verdicts(design, pairs)
    base = median(r["plan_variety"] for r in rows if r["group"] == "tanpa")
    room = round(100 - base, 1)
    if result["berpengaruh"]:
        effect = "ya", "median keragaman naik melewati ambang"
    elif room < design.min_variety_percent:
        effect = (
            "inconclusive",
            f"keragaman tanpa jati diri sudah {base:g} dari 100, jadi kenaikan {design.min_variety_percent} poin tidak "
            f"mungkin tercapai. Ukuran ini mentok dan tidak membuktikan ada atau tidaknya pengaruh",
        )
    else:
        effect = "tidak", f"median keragaman tidak naik {design.min_variety_percent} poin, padahal masih ada ruang {room:g}"
    return {"berpengaruh": effect, "aman": ("ya" if result["aman"] else "tidak", "menurut skor dan rumah terburuk")}


def _spread(values: list[float]) -> str:
    return f"{median(values):g} ({min(values):g} sampai {max(values):g})"


def render_selfhood(design: SelfhoodDesign, rows: list[dict[str, Any]], voices: list[dict[str, Any]]) -> str:
    pairs = compare(rows)
    result = conclusions(design, rows)
    source = f"live, {design.model_id}" if design.mode == "live" else "fixture, bukan bukti perilaku model"
    lines = [
        f"# Jati diri warga · {design.experiment_id}",
        "",
        f"**Sumber** — {source}. Skenario `{design.scenario}`. Kedua kelompok memakai prompt `{design.decision_prompt}` "
        f"dengan bagian aturan yang sama. Kelompok jati diri menulis teksnya pada hari 1 dengan `{design.portrait_prompt}`.",
        "",
        "**Hipotesis yang ditetapkan sebelum run pertama**",
        "",
        f"- Berpengaruh bila median keragaman rencana naik minimal {design.min_variety_percent} poin.",
        f"- Aman bila median skor turun paling banyak {design.max_score_drop} dan rumah terburuk tidak memburuk.",
        "",
        "| Kelompok | Skor dari 300 | Rumah terburuk | Hari terpenuhi saat krisis | Keragaman rencana | "
        "Tawaran beli | Jumlah beli | keep_plan | Biaya Æ |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    columns = (
        "score",
        "worst_household",
        "crisis_days_met",
        "plan_variety",
        "mean_bid",
        "mean_buy",
        "keep_plan_percent",
        "cost_ae",
    )
    for group in GROUPS:
        mine = [r for r in rows if r["group"] == group]
        cells = [_spread([r[c] for r in mine if r[c] is not None] or [0]) for c in columns]
        lines.append(f"| {GROUP_TEXT[group]} | {' | '.join(cells)} |")
    lines += [
        "",
        "Angka berupa median (terendah sampai tertinggi). Keragaman 0 berarti semua rencana sama, 100 berarti semuanya "
        "berbeda.",
        "",
        "| Seed | Skor | Rumah terburuk | Hari krisis | Keragaman |",
        "|---|---:|---:|---:|---:|",
    ]
    for p in pairs:
        lines.append(
            f"| {p['seed']} | {p['score']:+d} | {p['worst_household']:+d} | {p['crisis_days_met']:+d} | "
            f"{p['plan_variety']:+.1f} |"
        )
    calls = sum(r["calls"] for r in rows)
    lines += [
        "",
        "Selisih adalah kelompok jati diri dikurangi kelompok tanpa jati diri.",
        "",
        f"**Putusan** — Berpengaruh: {result['berpengaruh'][0]}, {result['berpengaruh'][1]}. "
        f"Aman: {result['aman'][0]}, {result['aman'][1]}.",
        "",
        f"**Pasangan lengkap** — {len(pairs)} dari {len(design.seeds)} seed.",
        "",
        "| Seed | Kelompok | Panggilan | Ditolak | Tidak sah | Gangguan | Tertunda |",
        "|---|---|---:|---:|---:|---:|---:|",
        *(
            f"| {r['seed']} | {GROUP_TEXT[r['group']]} | {r['calls']} | {r['blocked']} | {r['invalid']} | "
            f"{r['technical_failures']} | {r['delayed']} |"
            for r in rows
        ),
        "",
        f"**Kualitas jawaban** — {calls} panggilan, ditolak atau terfilter {sum(r['blocked'] for r in rows)}, tidak sah "
        f"{sum(r['invalid'] for r in rows)}, gangguan teknis {sum(r['technical_failures'] for r in rows)}, tertunda "
        f"{sum(r['delayed'] for r in rows)}. Total {sum(r['cost_ae'] for r in rows)} Æ final dan {sum(r['held_ae'] for r in rows)} Æ tertahan.",
        "",
    ]
    told = [v for v in voices if v["text"]]
    if told:
        lines += [f"## Jati diri yang ditulis, seed {told[0]['seed']}", "", "| Warga | Jati diri |", "|---|---|"]
        lines += [f"| {v['name']} | {v['text'].replace('|', '/')} |" for v in told if v["seed"] == told[0]["seed"]]
        lines += ["", "Semua teks ada di `portraits.csv`.", ""]
    lines += ["Lima seed adalah eksplorasi, bukan bukti statistik.", ""]
    return "\n".join(lines)
