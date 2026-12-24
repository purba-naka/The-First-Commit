from __future__ import annotations

import csv
from collections.abc import Callable
from pathlib import Path
from statistics import mean, median
from typing import Any

from .clock import Clock
from .models import TRAITS, AgentState, Event, GenesisSpec, RunConfig, RunManifest, Strict, WorldState
from .report import people
from .runs import DB_NAME, create_run, reopen
from .scenario import load_scenario

GROUPS = {"warisan": "inherit", "mutasi": "mutate", "acak": "random"}
GROUP_TEXT = {"warisan": "rata-rata orang tua", "mutasi": "rata-rata ditambah mutasi 5%", "acak": "sifat acak"}


class LineageDesign(Strict):
    experiment_id: str
    created_at: str
    scenario: str
    seeds: list[int]
    energy_ae: int
    genesis: GenesisSpec


def create_lineage_design(
    root: Path, seeds: list[int], clock: Clock, scenario: str = "pasar_fajar_generasi", energy_ae: int = 1_000_000
) -> tuple[Path, LineageDesign]:
    now = clock.utcnow()
    design = LineageDesign(
        experiment_id=f"silsilah-{now:%Y%m%dT%H%M%S}-fixture",
        created_at=now.isoformat(),
        scenario=scenario,
        seeds=seeds,
        energy_ae=energy_ae,
        genesis=GenesisSpec(),
    )
    path = root / design.experiment_id
    path.mkdir(parents=True)
    (path / "experiment.json").write_text(design.model_dump_json(indent=2) + "\n", encoding="utf-8", newline="\n")
    return path, design


def everyone(state: WorldState) -> dict[str, AgentState]:
    return {**state.archive, **state.agents}


def founders_with_living_descendants(state: WorldState) -> set[str]:
    folk = everyone(state)

    def roots(agent_id: str) -> set[str]:
        agent = folk[agent_id]
        return {agent_id} if not agent.parents else set().union(*(roots(p) for p in agent.parents))

    return set().union(*(roots(a) for a in state.agents)) if state.agents else set()


def measure_lineage(group: str, manifest: RunManifest, events: list[Event], state: WorldState) -> dict[str, Any]:
    folk = everyone(state)
    crises = [range(w.from_day, w.to_day + 1) for w in manifest.scenario.supply_windows]
    meals = [(e.day, e.payload["agent_id"], e.payload["met"]) for e in events if e.kind == "consumed"]
    heirs = [met for _, a, met in meals if folk[a].generation > 0]
    hard = [met for day, _, met in meals if any(day in crisis for crisis in crises)]
    final = [met for day, _, met in meals if day > manifest.config.days - 60]
    founders = [a for a in folk.values() if a.generation == 0]
    living = list(state.agents.values())
    row = {
        "group": group,
        "seed": manifest.config.seed,
        "births": sum(e.kind == "agent_born" for e in events),
        "archived": len(state.archive),
        "last_generation": max(a.generation for a in folk.values()),
        "mean_population": round(len(meals) / manifest.config.days, 1),
        "met_percent": round(100 * mean(m for *_, m in meals), 2),
        "heirs_met_percent": round(100 * mean(heirs), 2) if heirs else None,
        "crisis_met_percent": round(100 * mean(hard), 2),
        "last_60_days_percent": round(100 * mean(final), 2),
        "surviving_lines": len(founders_with_living_descendants(state)),
        "final_population": len(living),
        "collapsed": len({a.produces for a in living}) < 2,
    }
    for trait in TRAITS:
        row[f"{trait}_founders"] = round(mean(a.traits[trait] for a in founders) / 1000, 3)
        row[f"{trait}_living"] = round(mean(a.traits[trait] for a in living) / 1000, 3) if living else None
    return {**row, "run_id": manifest.run_id}


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def family_rows(state: WorldState) -> list[dict[str, Any]]:
    return [
        {
            "agent_id": a.agent_id,
            "name": a.name,
            "generation": a.generation,
            "parents": " ".join(a.parents),
            "ancestor": a.ancestor or "",
            "born_day": a.born_day,
            "status": a.status,
            "produces": a.produces,
            "days_met": a.days_met,
            "decisions": a.decisions,
            **{trait: a.traits.get(trait, 0) / 1000 for trait in TRAITS},
            "portrait": a.portrait.text if a.portrait else "",
        }
        for a in sorted(everyone(state).values(), key=lambda a: a.agent_id)
    ]


def render_family(manifest: RunManifest, events: list[Event], state: WorldState, limit: int = 60) -> str:
    folk = everyone(state)
    names = {h.agent_id: h.name for h in people(manifest, events)}
    lines = ["```mermaid", "flowchart TD"]
    for agent in sorted(folk.values(), key=lambda a: (a.generation, a.agent_id))[:limit]:
        mark = "" if agent.agent_id in state.agents else " †"
        lines.append(f"  {agent.agent_id}[{names[agent.agent_id]}{mark} · g{agent.generation}]")
        lines += [f"  {parent} --> {agent.agent_id}" for parent in agent.parents]
    lines.append("```")
    if len(folk) > limit:
        lines.append(f"\nMenampilkan {limit} dari {len(folk)} warga.")
    return "\n".join(lines)


def run_lineage(path: Path, clock: Clock, log: Callable[[str], None] = print) -> list[dict[str, Any]]:
    design = LineageDesign.model_validate_json((path / "experiment.json").read_text(encoding="utf-8"))
    scenario = load_scenario(design.scenario)
    rows, showcase = [], None
    for seed in design.seeds:
        for group, heredity in GROUPS.items():
            run_id = f"{design.experiment_id}-s{seed}-{group}"
            run = path / "runs" / run_id
            config = RunConfig(
                seed=seed,
                days=scenario.days,
                policy="instinct",
                energy_ae=design.energy_ae,
                genesis=design.genesis.model_copy(update={"heredity": heredity}),
            )
            if (run / DB_NAME).is_file():
                engine = reopen(run, clock)
            else:
                _, engine = create_run(path / "runs", scenario, config, [], clock, run_id=run_id)
            try:
                engine.run_until()
                events = engine.store.events()
                row = measure_lineage(group, engine.manifest, events, engine.state)
                if group == "mutasi" and showcase is None:
                    showcase = engine.manifest, events, engine.state
            finally:
                engine.close()
            rows.append(row)
            log(
                f"s{seed} {group:<8} lahir {row['births']}  generasi {row['last_generation']}  "
                f"terpenuhi {row['met_percent']}%  krisis {row['crisis_met_percent']}%"
            )
    _write_csv(path / "comparisons.csv", rows)
    (path / "decision.md").write_text(render_lineage(design, rows), encoding="utf-8", newline="\n")
    manifest, events, state = showcase
    _write_csv(path / "family.csv", family_rows(state))
    tree = f"# Silsilah {manifest.run_id}\n\nTanda † berarti sudah diarsipkan.\n\n{render_family(manifest, events, state)}\n"
    (path / "family.md").write_text(tree, encoding="utf-8", newline="\n")
    return rows


def _spread(values: list[float], unit: str = "") -> str:
    return f"{median(values):g}{unit} ({min(values):g} sampai {max(values):g})"


def render_lineage(design: LineageDesign, rows: list[dict[str, Any]]) -> str:
    lines = [
        f"# Warisan, mutasi atau acak · {design.experiment_id}",
        "",
        "Dunia tanpa LLM. Sifat diterjemahkan menjadi rencana oleh fungsi tetap `instinct`, jadi yang diuji adalah "
        "pewarisan strategi, bukan mutu model.",
        "",
        f"Skenario `{design.scenario}`, usia hidup {design.genesis.lifespan_days} hari, paling banyak "
        f"{design.genesis.max_population} rumah. Angka berupa median (terendah sampai tertinggi) antar seed.",
        "",
        "| Kelompok | Kebutuhan terpenuhi | Keturunan saja | Saat krisis | 60 hari terakhir | Rata-rata rumah | "
        "Generasi | Garis pendiri tersisa | Kota runtuh |",
        "|---|---|---|---|---|---|---|---|---:|",
    ]
    columns = (
        ("met_percent", "%"),
        ("heirs_met_percent", "%"),
        ("crisis_met_percent", "%"),
        ("last_60_days_percent", "%"),
        ("mean_population", ""),
        ("last_generation", ""),
        ("surviving_lines", ""),
    )
    for group in GROUPS:
        mine = [r for r in rows if r["group"] == group]
        cells = [_spread([r[name] for r in mine], unit) for name, unit in columns]
        ruined = f"{sum(r['collapsed'] for r in mine)}/{len(mine)}"
        lines.append(f"| {group} · {GROUP_TEXT[group]} | {' | '.join(cells)} | {ruined} |")
    lines += [
        "",
        "Persentase dihitung per rumah tangga per hari, termasuk rumah yang sedang tidur. Kota disebut runtuh bila "
        "warga yang tersisa hanya memproduksi satu jenis barang, sehingga tidak ada lagi yang bisa diperdagangkan.",
        "",
        "## Selisih berpasangan terhadap sifat acak",
        "",
        "| Seed | Warisan, saat krisis | Mutasi, saat krisis |",
        "|---|---:|---:|",
    ]
    table = {(r["seed"], r["group"]): r["crisis_met_percent"] for r in rows}
    for seed in design.seeds:
        gaps = [table[seed, g] - table[seed, "acak"] for g in ("warisan", "mutasi")]
        lines.append(f"| {seed} | {gaps[0]:+.1f} poin | {gaps[1]:+.1f} poin |")
    lines += [
        "",
        "## Pergeseran sifat dari pendiri ke warga yang masih hidup",
        "",
        "| Sifat | Pendiri | Warisan | Mutasi | Acak |",
        "|---|---:|---:|---:|---:|",
    ]
    for trait in TRAITS:
        start = median(r[f"{trait}_founders"] for r in rows)
        ends = [median(r[f"{trait}_living"] for r in rows if r["group"] == g) for g in GROUPS]
        cells = []
        for group, end in zip(GROUPS, ends, strict=True):
            mine = [r for r in rows if r["group"] == group]
            up = sum(r[f"{trait}_living"] > r[f"{trait}_founders"] for r in mine)
            cells.append(f"{end:.2f} (naik di {up}/{len(mine)})")
        lines.append(f"| {trait} | {start:.2f} | " + " | ".join(cells) + " |")
    lines += [
        "",
        "Sifat `ingin_tahu` tidak memengaruhi rencana di dunia ini. Pergeserannya adalah ukuran kebetulan, jadi sifat "
        "lain baru layak disebut terseleksi bila bergeser jauh lebih besar dan searah di semua seed.",
        "",
        "Lima seed adalah eksplorasi, bukan bukti statistik.",
        "",
    ]
    return "\n".join(lines)
