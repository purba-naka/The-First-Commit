from __future__ import annotations

import csv
import json
import shutil
import tempfile
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from statistics import median
from typing import Any

from .assembly import gini
from .chronicle import check_link, read_archive, write_chronicle
from .clock import Clock
from .fork import create_fork, origin_from_archive, origin_from_run
from .models import Event, RunConfig, RunManifest, SenateSpec, Strict, WorldState
from .runs import DB_NAME, create_run, open_laboratory
from .scenario import load_scenario

MEASURES = {
    "score": "kebutuhan terpenuhi",
    "worst_household": "rumah terburuk",
    "shortages": "kekurangan",
    "laws": "hukum berlaku",
    "lost_votes": "usulan kalah",
    "lost_to_quorum": "kalah karena kuorum",
    "paid_decisions": "keputusan berbayar",
    "thinking_gini": "ketimpangan berpikir",
    "politics_ae": "biaya politik Æ",
}
BRANCHES: dict[str, tuple[int, dict[str, Any]]] = {
    "tetap": (12, {}),
    "kuorum": (12, {"senate.quorum_percent": 30}),
    "merata": (10, {"senate.mode": "equal"}),
    "beasiswa": (10, {"senate.mode": "merit"}),
}
BRANCH_TEXT = {
    "tetap": "tanpa perubahan",
    "kuorum": "kuorum 60% menjadi 30% sebelum voting hari 13",
    "merata": "kas dibagi rata mulai hari 11",
    "beasiswa": "kas untuk yang paling hemat mulai hari 11",
}


class Hypothesis(Strict):
    name: str
    text: str
    threshold: int


class TimelineDesign(Strict):
    experiment_id: str
    created_at: str
    scenarios: list[str]
    seeds: list[int]
    energy_ae: int
    senate: SenateSpec
    branches: dict[str, tuple[int, dict[str, Any]]]
    hypotheses: list[Hypothesis]


HYPOTHESES = [
    Hypothesis(
        name="kendali",
        text="Cabang tanpa perubahan menghasilkan event yang sama persis dengan induknya di semua dunia.",
        threshold=100,
    ),
    Hypothesis(
        name="hukum",
        text="Kuorum 30% menghasilkan lebih banyak hukum daripada cabang tetap di minimal 60% dunia.",
        threshold=60,
    ),
    Hypothesis(
        name="skor",
        text="Median selisih skor kuorum terhadap cabang tetap tidak lebih dari 2.",
        threshold=2,
    ),
    Hypothesis(
        name="beasiswa",
        text="Beasiswa lebih merata daripada bagi rata, Gini lebih kecil di minimal 60% dunia.",
        threshold=60,
    ),
]


class NotRelated(ValueError):
    pass


def _flat(body: dict[str, Any], prefix: str = "") -> dict[str, Any]:
    flat = {}
    for key, value in body.items():
        flat |= _flat(value, f"{prefix}{key}.") if isinstance(value, dict) and value else {f"{prefix}{key}": value}
    return flat


def rule_diff(a: RunManifest, b: RunManifest) -> dict[str, list[Any]]:
    left, right = (_flat(m.config.model_dump(mode="json", exclude={"seconds_per_day"})) for m in (a, b))
    return {k: [left.get(k), right.get(k)] for k in sorted({*left, *right}) if left.get(k) != right.get(k)}


def shared_point(a: RunManifest, b: RunManifest) -> tuple[int, int]:
    for child, parent in ((b, a), (a, b)):
        if child.fork and child.parent_id == parent.world_id:
            return child.fork.fork_day, child.fork.fork_seq
    if a.fork and b.fork and a.parent_id == b.parent_id and a.fork.parent_state_sha256 == b.fork.parent_state_sha256:
        return a.fork.fork_day, a.fork.fork_seq
    raise NotRelated(f"{a.world_id} dan {b.world_id} tidak berasal dari titik yang sama")


def _same(a: Event, b: Event) -> bool:
    return a.model_copy(update={"world_id": b.world_id}) == b


def first_difference(a: list[Event], b: list[Event]) -> tuple[Event | None, Event | None] | None:
    for left, right in zip(a, b):
        if not _same(left, right):
            return left, right
    if len(a) == len(b):
        return None
    return (a[len(b)], None) if len(a) > len(b) else (None, b[len(a)])


def measure(events: list[Event], state: WorldState) -> dict[str, Any]:
    met = Counter(e.payload["agent_id"] for e in events if e.kind == "consumed" and e.payload["met"])
    thought = Counter(
        e.payload["owner_id"] for e in events if e.kind == "attempt_recorded" and not e.payload.get("civic")
    )
    lost = [e.payload["detail"] for e in events if e.kind == "vote_closed" and not e.payload["passed"]]
    return {
        "score": sum(met.values()),
        "worst_household": min(met[a] for a in state.agents),
        "shortages": sum(e.kind == "consumed" and not e.payload["met"] for e in events),
        "laws": sum(e.kind == "law_enacted" for e in events),
        "lost_votes": len(lost),
        "lost_to_quorum": sum(detail.startswith("kuorum") for detail in lost),
        "paid_decisions": sum(thought.values()),
        "thinking_gini": gini([thought[a] for a in state.agents]),
        "politics_ae": sum(e.payload["cost_ae"] for e in events if e.kind == "civic_answer"),
    }


def compare_worlds(path_a: Path, path_b: Path, clock: Clock) -> dict[str, Any]:
    sides = []
    for path in (path_a, path_b):
        store = open_laboratory(path, clock, "compare")
        try:
            sides.append((store.manifest(), store.events(), store.checkpoint()))
        finally:
            store.close()
    (a, events_a, state_a), (b, events_b, state_b) = sides
    fork_day, fork_seq = shared_point(a, b)
    last_day = min(state_a.day, state_b.day)
    after_a, after_b = ([e for e in events if e.seq > fork_seq and e.day <= last_day] for events in (events_a, events_b))
    scores = [{e.day: e.payload["score"] for e in part if e.kind == "day_closed"} for part in (after_a, after_b)]
    difference = first_difference(after_a, after_b)
    return {
        "a": a,
        "b": b,
        "fork_day": fork_day,
        "last_day": last_day,
        "rules": rule_diff(a, b),
        "measures": [measure(after_a, state_a), measure(after_b, state_b)],
        "identical": difference is None,
        "first_difference": difference,
        "daily": {day: (scores[0][day], scores[1][day]) for day in sorted(scores[0])},
    }


def _show(value: Any) -> str:
    return "-" if value is None else json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else str(value)


def render_comparison(c: dict[str, Any]) -> str:
    a, b = c["a"], c["b"]
    lines = [
        f"# Dua sejarah · {a.world_id} dan {b.world_id}",
        "",
        f"Keduanya sama sampai akhir hari {c['fork_day']}. Angka di bawah menghitung hari {c['fork_day'] + 1} sampai "
        f"{c['last_day']}.",
        "",
        "| Manifest | A | B |",
        "|---|---|---|",
    ]
    for name, read in {
        "world_id": lambda m: m.world_id,
        "parent_id": lambda m: m.parent_id,
        "fork_event_id": lambda m: m.fork.fork_event_id if m.fork else None,
        "skema": lambda m: m.schema_version,
        "aturan": lambda m: m.rules_version,
        "seed": lambda m: m.config.seed,
        "checksum": lambda m: m.content_sha256[:16],
    }.items():
        lines.append(f"| {name} | {_show(read(a))} | {_show(read(b))} |")
    lines += ["", "## Aturan yang berbeda", ""]
    if c["rules"]:
        lines += ["| Aturan | A | B |", "|---|---|---|"]
        lines += [f"| `{key}` | {_show(left)} | {_show(right)} |" for key, (left, right) in c["rules"].items()]
    else:
        lines.append("Tidak ada.")
    lines += ["", "## Hasil", "", "| Ukuran | A | B | Selisih |", "|---|---|---|---|"]
    left, right = c["measures"]
    for key, text in MEASURES.items():
        lines.append(f"| {text} | {left[key]} | {right[key]} | {right[key] - left[key]:+g} |")
    lines.append("")
    if c["identical"]:
        lines.append("Semua event sama persis selain ID dunia.")
    else:
        ids = [f"`{e.event_id}` ({e.kind})" if e else "tidak ada" for e in c["first_difference"]]
        lines.append(f"Perbedaan pertama: A {ids[0]}, B {ids[1]}.")
        days = [f"hari {day} {x} dan {y}" for day, (x, y) in c["daily"].items() if x != y]
        lines.append(f"Skor harian berbeda pada {', '.join(days)}." if days else "Skor harian sama di semua hari.")
    return "\n".join(lines) + "\n"


def create_timeline_design(
    root: Path, scenarios: list[str], seeds: list[int], clock: Clock, energy_ae: int = 15_000
) -> tuple[Path, TimelineDesign]:
    now = clock.utcnow()
    design = TimelineDesign(
        experiment_id=f"cabang-{now:%Y%m%dT%H%M%S}-fixture",
        created_at=now.isoformat(),
        scenarios=scenarios,
        seeds=seeds,
        energy_ae=energy_ae,
        senate=SenateSpec(),
        branches=BRANCHES,
        hypotheses=HYPOTHESES,
    )
    path = root / design.experiment_id
    path.mkdir(parents=True)
    (path / "experiment.json").write_text(design.model_dump_json(indent=2) + "\n", encoding="utf-8", newline="\n")
    return path, design


def restore_drill(chronicle: Path, world: str, day: int, clock: Clock) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        clean = Path(folder) / "salinan"
        shutil.copytree(chronicle, clean, ignore=shutil.ignore_patterns(".git"))
        archive = read_archive(clean, world)
        path, engine = create_fork(Path(folder) / "runs", origin_from_archive(archive, day), {}, clock)
        try:
            engine.run_until()
            events, manifest = engine.store.events(), engine.manifest
        finally:
            engine.close()
    original = [e for e in archive.events if e.day > day]
    replayed = [e.model_copy(update={"payload": {k: v for k, v in e.payload.items() if k != "attempt_id"}}) for e in events]
    return {
        "world_id": world,
        "restored_id": manifest.world_id,
        "day": day,
        "events": len(events),
        "identical": first_difference(original, replayed) is None,
    }


def _verdicts(design: TimelineDesign, rows: list[dict[str, Any]]) -> list[str]:
    by = {(r["scenario"], r["seed"], r["branch"]): r for r in rows}
    places = [(name, seed) for name in design.scenarios for seed in design.seeds]
    limits = {h.name: h.threshold for h in design.hypotheses}

    def share(holds: Callable[[tuple[str, int]], bool]) -> float:
        return 100 * sum(holds(p) for p in places) / len(places)

    same = share(lambda p: by[*p, "tetap"]["identical_to_parent"])
    laws = share(lambda p: by[*p, "kuorum"]["laws"] > by[*p, "tetap"]["laws"])
    gap = median(by[*p, "kuorum"]["score"] - by[*p, "tetap"]["score"] for p in places)
    fairer = share(lambda p: by[*p, "beasiswa"]["thinking_gini"] < by[*p, "merata"]["thinking_gini"])
    found = {
        "kendali": (same >= limits["kendali"], f"{same:g}% dunia"),
        "hukum": (laws >= limits["hukum"], f"{laws:g}% dunia"),
        "skor": (abs(gap) <= limits["skor"], f"median selisih {gap:+g}"),
        "beasiswa": (fairer >= limits["beasiswa"], f"{fairer:g}% dunia"),
    }
    return [
        f"- **{'Terpenuhi' if found[h.name][0] else 'Tidak terpenuhi'}** · {h.text} Hasil: {found[h.name][1]}."
        for h in design.hypotheses
    ]


def _spread(values: list[Any]) -> str:
    return f"{median(values):g} ({min(values):g} sampai {max(values):g})"


def render_timelines(design: TimelineDesign, rows: list[dict[str, Any]], drills: list[dict[str, Any]]) -> str:
    lines = [
        f"# Satu masa lalu, empat masa depan · {design.experiment_id}",
        "",
        "Hasil fixture. Sikap politik warga berasal dari rumus buatan tangan, jadi angka ini menguji mesin cabang dan "
        "aturan main, bukan pilihan LLM.",
        "",
        "Setiap dunia induk memakai cara `pilihan` dari fase 09. Hipotesis dan ambang ditulis di experiment.json "
        "sebelum run. Angka berupa median (terendah sampai tertinggi) sejak hari setelah cabang.",
        "",
        "## Hipotesis",
        "",
        *_verdicts(design, rows),
        "",
    ]
    columns = ("score", "worst_household", "laws", "lost_to_quorum", "thinking_gini", "politics_ae")
    for name in design.scenarios:
        for day in sorted({day for day, _ in design.branches.values()}):
            pair = [branch for branch, (start, _) in design.branches.items() if start == day]
            mine = {b: [r for r in rows if r["scenario"] == name and r["branch"] == b] for b in pair}
            most = max(r["score"] + r["shortages"] for r in mine[pair[0]])
            lines += [
                f"## {name}, cabang setelah hari {day}",
                "",
                f"Skor tertinggi yang mungkin {most}.",
                "",
                "| Cabang | " + " | ".join(MEASURES[c][0].upper() + MEASURES[c][1:] for c in columns) + " |",
                "|---|" + "---|" * len(columns),
            ]
            for branch in pair:
                cells = [_spread([r[c] for r in mine[branch]]) for c in columns]
                lines.append(f"| {branch} · {BRANCH_TEXT[branch]} | {' | '.join(cells)} |")
            lines.append("")
    lines += [
        "## Pemulihan dari salinan bersih",
        "",
        "Arsip disalin tanpa folder .git, dibaca ulang, lalu dilanjutkan offline.",
        "",
    ]
    for d in drills:
        verdict = "sama persis dengan rekaman asli" if d["identical"] else "BERBEDA dari rekaman asli"
        lines.append(f"- `{d['world_id']}` dipulihkan dari hari {d['day']} sebagai `{d['restored_id']}`, {d['events']} event, {verdict}.")
    lines += ["", "Lima seed adalah eksplorasi, bukan bukti statistik.", ""]
    return "\n".join(lines)


def run_timelines(path: Path, clock: Clock, log: Callable[[str], None] = print) -> list[dict[str, Any]]:
    design = TimelineDesign.model_validate_json((path / "experiment.json").read_text(encoding="utf-8"))
    runs, chronicle = path / "runs", path / "chronicle"
    rows, bases = [], []

    def quiet(line: str) -> None:
        return None

    for name in design.scenarios:
        scenario = load_scenario(name)
        for seed in design.seeds:
            base = f"{design.experiment_id}-{name}-s{seed}"
            bases.append(base)
            config = RunConfig(
                seed=seed,
                days=scenario.days,
                strategy="planned",
                fixture_policy="planner",
                energy_ae=design.energy_ae,
                senate=design.senate,
            )
            parent = runs / f"{base}-induk"
            if not (parent / DB_NAME).is_file():
                _, engine = create_run(runs, scenario, config, [], clock, run_id=parent.name)
                engine.run_until()
                engine.close()
            for branch, (day, changes) in design.branches.items():
                child = runs / f"{base}-{branch}"
                if not (child / DB_NAME).is_file():
                    _, engine = create_fork(runs, origin_from_run(parent, day, clock), changes, clock, run_id=child.name)
                    engine.run_until()
                    engine.close()
                found = compare_worlds(parent, child, clock)
                rows.append(
                    {
                        "scenario": name,
                        "seed": seed,
                        "branch": branch,
                        "fork_day": day,
                        **found["measures"][1],
                        "identical_to_parent": found["identical"],
                        "world_id": found["b"].world_id,
                        "parent_id": found["b"].parent_id,
                        "fork_event_id": found["b"].fork.fork_event_id,
                    }
                )
                log(f"{name} s{seed} {branch:<9} skor {rows[-1]['score']}  hukum {rows[-1]['laws']}  sama {found['identical']}")

    laws = {(r["scenario"], r["seed"], r["branch"]): r["laws"] for r in rows}
    places = [(name, seed) for name in design.scenarios for seed in design.seeds]
    changed = [i for i, p in enumerate(places) if laws[*p, "tetap"] != laws[*p, "kuorum"]]
    base = bases[changed[0] if changed else 0]
    pair = [runs / f"{base}-{branch}" for branch in ("tetap", "kuorum")]
    showcase = compare_worlds(*pair, clock)
    for run in (runs / f"{base}-induk", *pair):
        write_chronicle(run, chronicle, clock, quiet)
    for manifest in (showcase["a"], showcase["b"]):
        log(f"{manifest.world_id}: {check_link(chronicle, read_archive(chronicle, manifest.world_id))}")
    drills = [
        restore_drill(chronicle, showcase["b"].parent_id, 10, clock),
        restore_drill(chronicle, showcase["b"].world_id, 20, clock),
    ]
    with (path / "comparisons.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    (path / "decision.md").write_text(render_timelines(design, rows, drills), encoding="utf-8", newline="\n")
    (path / "two-histories.md").write_text(render_comparison(showcase), encoding="utf-8", newline="\n")
    for side in ("a", "b"):
        text = showcase[side].model_dump_json(indent=2) + "\n"
        (path / f"manifest-{side}.json").write_text(text, encoding="utf-8", newline="\n")
    shutil.copyfile(chronicle / showcase["b"].world_id / "story.md", path / "story-b.md")
    return rows
