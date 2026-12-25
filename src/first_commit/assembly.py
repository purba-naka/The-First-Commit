from __future__ import annotations

import csv
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from statistics import median
from typing import Any

from .clock import Clock
from .models import Event, RunConfig, RunManifest, SenateSpec, Strict, WorldState
from .report import people
from .runs import DB_NAME, create_run, fork_opening, open_laboratory, reopen
from .scenario import load_scenario

WAYS = {"tanpa": "none", "merata": "equal", "beasiswa": "merit", "pilihan": "free"}
WAY_TEXT = {
    "tanpa": "tanpa kelompok",
    "merata": "kas dibagi rata",
    "beasiswa": "kas untuk yang paling hemat",
    "pilihan": "warga memilih sendiri",
}
RULE_TEXT = {"equal": "dibagi rata", "merit": "untuk yang paling hemat", "need": "untuk yang kekurangan"}
CHOICE_TEXT = {"yes": "setuju", "no": "tolak", "abstain": "abstain"}


class AssemblyDesign(Strict):
    experiment_id: str
    created_at: str
    scenarios: list[str]
    seeds: list[int]
    energy_ae: int
    senate: SenateSpec


def create_assembly_design(
    root: Path, scenarios: list[str], seeds: list[int], clock: Clock, energy_ae: int = 15_000
) -> tuple[Path, AssemblyDesign]:
    now = clock.utcnow()
    design = AssemblyDesign(
        experiment_id=f"senat-{now:%Y%m%dT%H%M%S}-fixture",
        created_at=now.isoformat(),
        scenarios=scenarios,
        seeds=seeds,
        energy_ae=energy_ae,
        senate=SenateSpec(),
    )
    path = root / design.experiment_id
    path.mkdir(parents=True)
    (path / "experiment.json").write_text(design.model_dump_json(indent=2) + "\n", encoding="utf-8", newline="\n")
    return path, design


def gini(values: list[int]) -> float:
    ordered, total = sorted(values), sum(values)
    if not total:
        return 0.0
    n = len(ordered)
    return round(sum((2 * i - n - 1) * v for i, v in enumerate(ordered, 1)) / (n * total), 3)


def measure_assembly(way: str, manifest: RunManifest, events: list[Event], state: WorldState) -> dict[str, Any]:
    folk = list(state.agents.values())
    kinds = Counter(e.kind for e in events)
    asked = [e.payload for e in events if e.kind == "decision_made" and e.payload["source"] != "rule"]
    laws = [e.payload for e in events if e.kind == "law_enacted" and e.payload["proposal_id"]]
    opened = {e.payload["proposal_id"]: e.payload for e in events if e.kind == "proposal_opened"}
    authors = Counter(opened[law["proposal_id"]]["author"] for law in laws)
    votes = Counter(e.payload["proposal_id"] for e in events if e.kind == "vote_cast")
    rolls = sum(len(p["roll"]) for p in opened.values())
    return {
        "scenario": manifest.scenario.scenario_id,
        "seed": manifest.config.seed,
        "way": way,
        "score": state.score,
        "worst_household": min(a.days_met for a in folk),
        "paid_decisions": sum(a.paid_decisions for a in folk),
        "never_thought": sum(a.paid_decisions == 0 for a in folk),
        "thinking_gini": gini([a.paid_decisions for a in folk]),
        "denied": sum(p["outcome"] == "budget_denied" for p in asked),
        "politics_ae": sum(e.payload["cost_ae"] for e in events if e.kind == "civic_answer"),
        "members": max((len(g.members) for g in state.groups.values()), default=0),
        "laws": kinds["law_enacted"],
        "returned": kinds["proposal_returned"],
        "failed": sum(e.kind == "vote_closed" and not e.payload["passed"] for e in events),
        "turnout_percent": round(100 * sum(votes.values()) / rolls) if rolls else None,
        "top_author_percent": round(100 * max(authors.values()) / len(laws)) if laws else None,
        "run_id": manifest.run_id,
    }


def run_assembly(path: Path, clock: Clock, log: Callable[[str], None] = print) -> list[dict[str, Any]]:
    design = AssemblyDesign.model_validate_json((path / "experiment.json").read_text(encoding="utf-8"))
    rows, showcase = [], None
    for name in design.scenarios:
        scenario = load_scenario(name)
        for seed in design.seeds:
            for way, mode in WAYS.items():
                run_id = f"{design.experiment_id}-{name}-s{seed}-{way}"
                run = path / "runs" / run_id
                config = RunConfig(
                    seed=seed,
                    days=scenario.days,
                    strategy="planned",
                    fixture_policy="planner",
                    energy_ae=design.energy_ae,
                    senate=design.senate.model_copy(update={"mode": mode}),
                )
                if (run / DB_NAME).is_file():
                    engine = reopen(run, clock)
                else:
                    _, engine = create_run(path / "runs", scenario, config, [], clock, run_id=run_id)
                try:
                    engine.run_until()
                    events = engine.store.events()
                    row = measure_assembly(way, engine.manifest, events, engine.state)
                    if way == "pilihan" and showcase is None and row["laws"]:
                        showcase = engine.manifest, events
                finally:
                    engine.close()
                rows.append(row)
                log(
                    f"{name} s{seed} {way:<9} skor {row['score']}  terburuk {row['worst_household']}  "
                    f"tak pernah berpikir {row['never_thought']}  hukum {row['laws']}"
                )
    with (path / "comparisons.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    (path / "decision.md").write_text(render_assembly(design, rows), encoding="utf-8", newline="\n")
    if showcase:
        text = f"# Kronologi hukum · {showcase[0].run_id}\n\n{render_laws(*showcase)}\n"
        (path / "laws.md").write_text(text, encoding="utf-8", newline="\n")
    return rows


def _spread(values: list[Any]) -> str:
    known = [v for v in values if v is not None]
    return f"{median(known):g} ({min(known):g} sampai {max(known):g})" if known else "N/A"


def render_assembly(design: AssemblyDesign, rows: list[dict[str, Any]]) -> str:
    lines = [
        f"# Siapa yang boleh berpikir? · {design.experiment_id}",
        "",
        "Hasil fixture. Sikap politik warga berasal dari rumus buatan tangan, jadi angka ini menguji aturan main, bukan "
        "pilihan LLM.",
        "",
        f"Semua dunia mulai dengan jatah timpang dari total {design.energy_ae} Æ, sekitar separuh kebutuhan kota. "
        f"Iuran {design.senate.dues_percent}% setiap {design.senate.period_days} hari. Angka berupa median (terendah "
        "sampai tertinggi).",
        "",
    ]
    columns = ("score", "worst_household", "thinking_gini", "never_thought", "paid_decisions", "politics_ae")
    for name in design.scenarios:
        lines += [
            f"## {name}",
            "",
            "| Cara | Skor dari 300 | Rumah terburuk | Ketimpangan berpikir | Tak pernah berpikir | Keputusan berbayar | "
            "Biaya politik Æ |",
            "|---|---|---|---|---|---|---|",
        ]
        for way in WAYS:
            mine = [r for r in rows if r["scenario"] == name and r["way"] == way]
            cells = [_spread([r[c] for r in mine]) for c in columns]
            lines.append(f"| {way} · {WAY_TEXT[way]} | {' | '.join(cells)} |")
        lines.append("")
    chosen = [r for r in rows if r["way"] == "pilihan"]
    empty = sum(r["members"] == 0 for r in chosen)
    lines += [
        "Ketimpangan memakai koefisien Gini atas jumlah keputusan berbayar. Nol berarti semua warga punya kesempatan sama.",
        "",
        "## Demokrasi",
        "",
        f"- Dunia tanpa kelompok yang terbentuk: {empty} dari {len(chosen)}.",
        f"- Hukum berlaku {sum(r['laws'] for r in chosen)}, usulan kalah {sum(r['failed'] for r in chosen)}, "
        f"dikembalikan karena kas atau hak berubah {sum(r['returned'] for r in chosen)}.",
        f"- Kehadiran pemilih {_spread([r['turnout_percent'] for r in chosen])} persen.",
        f"- Porsi hukum dari satu pengusul teratas {_spread([r['top_author_percent'] for r in chosen])} persen.",
        "- Inovasi bersih N/A. Tidak ada penemuan skill di dunia ini.",
        "",
        "Lima seed adalah eksplorasi, bukan bukti statistik.",
        "",
    ]
    return "\n".join(lines)


def render_laws(manifest: RunManifest, events: list[Event], opening: WorldState | None = None) -> str:
    names = {h.agent_id: h.name for h in people(manifest, events, opening)}
    lines = []
    for e in events:
        p, text = e.payload, None
        if e.kind == "group_founded":
            c = p["constitution"]
            text = (
                f"{p['name']} berdiri dengan {len(p['members'])} anggota. Konstitusi versi {c['version']}: kuorum "
                f"{c['quorum_percent']}%, mayoritas sederhana, seri gagal, iuran {c['dues_percent']}%"
            )
        elif e.kind == "assembly_failed":
            text = f"kelompok tidak terbentuk, hanya {len(p['willing'])} warga bersedia dari {p['needed']} yang dibutuhkan"
        elif e.kind == "member_joined":
            text = f"{names[p['agent_id']]} bergabung"
        elif e.kind == "member_left":
            text = f"{names[p['agent_id']]} keluar"
        elif e.kind == "dues_paid":
            text = f"iuran {sum(p['payments'].values())} Æ dari {len(p['payments'])} anggota"
        elif e.kind == "proposal_opened":
            m = p["measure"]
            text = (
                f"{names[p['author']]} mengusulkan {m['total_ae']} Æ {RULE_TEXT[m['rule']]} ({p['proposal_id']}), "
                f"{len(p['roll'])} pemilih terdaftar"
            )
        elif e.kind == "proposal_rejected":
            text = f"usulan {names.get(p['author'], p['author'])} ditolak sebelum voting: {p['reason']}"
        elif e.kind == "vote_rejected":
            text = f"suara {names.get(p['voter'], p['voter'])} untuk {p['proposal_id']} tidak sah: {p['reason']}"
        elif e.kind == "vote_closed":
            text = f"{p['proposal_id']} {'lolos' if p['passed'] else 'kalah'}: {p['detail']}"
        elif e.kind == "proposal_returned":
            text = f"{p['proposal_id']} dikembalikan untuk revisi: {p['reason']}"
        elif e.kind == "law_enacted":
            paid = ", ".join(f"{names[k]} {v}" for k, v in sorted(p["payments"].items(), key=lambda kv: -kv[1]))
            origin = p["proposal_id"] or "ketetapan tanpa voting"
            text = f"hukum versi {p['law_version']} berlaku ({origin}), {RULE_TEXT[p['rule']]}: {paid}"
        if text:
            lines.append(f"- Hari {e.day} · `{e.event_id}` · {text}")
    return "\n".join(lines) or "tidak pernah ada kelompok di run ini"


def laws_of(run: Path, clock: Clock) -> str:
    store = open_laboratory(run, clock, "laws")
    try:
        return render_laws(store.manifest(), store.events(), fork_opening(store))
    finally:
        store.close()
