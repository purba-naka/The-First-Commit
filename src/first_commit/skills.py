from __future__ import annotations

import csv
from pathlib import Path
from statistics import median
from typing import Any, Literal

from pydantic import ValidationError

from .akasha import fidelity, tell
from .chronos import Engine
from .clock import Clock
from .models import RULES_VERSION, Event, Outcome, RunConfig, RunManifest, Skill, StoryClaims, Strict
from .scenario import build_manifest, load_scenario
from .store import RunStore

HELD_OUT = {
    1: ("pasar_fajar_ketat", "pasar_fajar_geser", "pasar_fajar"),
    2: ("pasar_fajar_ketat", "pasar_fajar_geser", "pasar_fajar_paceklik"),
}


def held_out_worlds(skill: Skill) -> list[tuple[str, int]]:
    names = HELD_OUT[min(skill.version, max(HELD_OUT))]
    first = 43 + 10 * (skill.version - 1)
    return [(name, seed) for name in names if name != skill.origin_scenario for seed in range(first, first + 3)]


class SkillRejected(ValueError):
    pass


class CatalogEntry(Strict):
    skill: Skill
    status: Literal["published", "rejected", "disabled"]
    verified_at: str
    worlds: int
    score_gain: float
    worst_gain: float
    note: str


class Catalog(Strict):
    entries: dict[str, CatalogEntry] = {}


class Saving(Strict):
    skill: str
    run_id: str
    comparator_ae: int
    actual_ae: int


class SavingsBook(Strict):
    research_ae: int = 0
    validation_ae: int = 0
    maintenance_ae: int = 0
    savings: list[Saving] = []

    def record(self, saving: Saving) -> SavingsBook:
        known = {(s.skill, s.run_id): s for s in self.savings}
        if (saving.skill, saving.run_id) in known:
            if known[saving.skill, saving.run_id] != saving:
                raise ValueError(f"penghematan {saving.run_id} sudah dicatat dengan angka lain")
            return self
        return self.model_copy(update={"savings": [*self.savings, saving]})

    @property
    def net_ae(self) -> int:
        gross = sum(s.comparator_ae - s.actual_ae for s in self.savings)
        return gross - self.research_ae - self.validation_ae - self.maintenance_ae


def parse_proposal(text: str, outcome: Outcome = "ok") -> Skill:
    if outcome != "ok":
        raise SkillRejected("usulan dari jawaban yang diblokir atau gagal tidak diterima")
    try:
        skill = Skill.model_validate_json(text)
    except ValidationError as error:
        kinds = ",".join(sorted({e["type"] for e in error.errors()}))
        raise SkillRejected(f"usulan tidak sah: {kinds}") from None
    if skill.prerequisites.rules_version != RULES_VERSION:
        raise SkillRejected(f"usulan dibuat untuk aturan {skill.prerequisites.rules_version}")
    return skill


def load_catalog_file(path: Path) -> Catalog:
    return Catalog.model_validate_json(path.read_text(encoding="utf-8")) if path.is_file() else Catalog()


def save_catalog_file(path: Path, catalog: Catalog) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(catalog.model_dump_json(indent=2) + "\n", encoding="utf-8", newline="\n")


def play(scenario_name: str, seed: int, clock: Clock, skill: Skill | None, users: list[str]) -> dict[str, int]:
    scenario = load_scenario(scenario_name)
    config = RunConfig(
        seed=seed, days=scenario.days, skills=[skill] if skill else [], skill_users=users if skill else []
    )
    store = RunStore(":memory:", clock)
    engine = Engine.create(store, build_manifest(scenario, config, clock.utcnow().isoformat()), clock)
    try:
        engine.run_until()
        return {agent_id: agent.days_met for agent_id, agent in engine.state.agents.items()}
    finally:
        engine.close()


def verify_skill(root: Path, skill: Skill, clock: Clock) -> tuple[CatalogEntry, list[dict[str, Any]]]:
    catalog_path = root / "catalog.json"
    catalog = load_catalog_file(catalog_path)
    known = catalog.entries.get(skill.key)
    if known and known.skill != skill:
        raise SkillRejected(f"{skill.key} sudah ada dengan isi berbeda, naikkan versinya")
    if known and known.status == "disabled":
        raise SkillRejected(f"{skill.key} sudah dinonaktifkan: {known.note}")
    rows = []
    for name, seed in held_out_worlds(skill):
        everyone = sorted(h.agent_id for h in load_scenario(name).households)
        before = play(name, seed, clock, None, [])
        for adoption, users in (("semua", everyone), ("separuh", everyone[::2])):
            after = play(name, seed, clock, skill, users)
            others = [a for a in everyone if a not in users]
            rows.append(
                {
                    "scenario": name,
                    "seed": seed,
                    "adoption": adoption,
                    "score_before": sum(before.values()),
                    "score_after": sum(after.values()),
                    "worst_before": min(before.values()),
                    "worst_after": min(after.values()),
                    "user_gain_days": sum(after[a] - before[a] for a in users),
                    "other_gain_days": sum(after[a] - before[a] for a in others),
                }
            )
    safe = all(r["score_after"] >= r["score_before"] and r["worst_after"] >= r["worst_before"] for r in rows)
    entry = CatalogEntry(
        skill=skill,
        status="published" if safe else "rejected",
        verified_at=clock.utcnow().isoformat(),
        worlds=len(rows),
        score_gain=median(r["score_after"] - r["score_before"] for r in rows),
        worst_gain=median(r["worst_after"] - r["worst_before"] for r in rows),
        note="lulus di skenario yang tidak dipakai saat penemuan" if safe else "menurunkan standar di sebagian dunia uji",
    )
    catalog.entries[skill.key] = entry
    save_catalog_file(catalog_path, catalog)
    folder = root / skill.key.replace("@", "-v")
    folder.mkdir(parents=True, exist_ok=True)
    _write_csv(folder / "verification.csv", rows)
    return entry, rows


def disable_skill(root: Path, key: str, reason: str) -> None:
    path = root / "catalog.json"
    catalog = load_catalog_file(path)
    if key not in catalog.entries:
        raise LookupError(f"skill {key} tidak ada di katalog")
    catalog.entries[key] = catalog.entries[key].model_copy(update={"status": "disabled", "note": reason})
    save_catalog_file(path, catalog)


def published(root: Path, key: str) -> Skill:
    entry = load_catalog_file(root / "catalog.json").entries.get(key)
    if entry is None:
        raise LookupError(f"skill {key} tidak ada di katalog")
    if entry.status != "published":
        raise SkillRejected(f"{key} berstatus {entry.status}: {entry.note}")
    return entry.skill


def value_skill(root: Path, key: str, experiment: Path, clock: Clock) -> tuple[SavingsBook, list[dict[str, Any]]]:
    skill = published(root, key)
    with (experiment / "comparisons.csv").open(encoding="utf-8", newline="") as file:
        past = {(r["scenario"], int(r["seed"]), r["group"]): r for r in csv.DictReader(file)}
    rows, book = [], SavingsBook()
    for scenario_name, seed in sorted({(s, n) for s, n, _ in past}):
        users = sorted(h.agent_id for h in load_scenario(scenario_name).households)
        after = play(scenario_name, seed, clock, skill, users)
        groups = {g: past[scenario_name, seed, g] for g in "ABC"}
        rows.append(
            {
                "scenario": scenario_name,
                "seed": seed,
                **{f"score_{g}": int(r["score"]) for g, r in groups.items()},
                "score_skill": sum(after.values()),
                **{f"worst_{g}": int(r["worst_household"]) for g, r in groups.items()},
                "worst_skill": min(after.values()),
                "cost_C": int(groups["C"]["cost_ae"]),
                "cost_skill": 0,
                "discovery": scenario_name == skill.origin_scenario,
            }
        )
        book = book.record(
            Saving(skill=key, run_id=groups["C"]["run_id"], comparator_ae=int(groups["C"]["cost_ae"]), actual_ae=0)
        )
    folder = root / key.replace("@", "-v")
    _write_csv(folder / "before_after.csv", rows)
    burden = sum(int(r["cost_ae"]) for r in past.values())
    (folder / "value.md").write_text(render_value(skill, rows, book, burden, experiment), "utf-8", newline="\n")
    return book, rows


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def render_value(
    skill: Skill, rows: list[dict[str, Any]], book: SavingsBook, burden: int, experiment: Path
) -> str:
    saved = [s.comparator_ae - s.actual_ae for s in book.savings]
    per_world = sum(saved) / len(saved)
    lines = [
        f"# Nilai skill {skill.key}",
        "",
        f"**{skill.title}.** Penemu {skill.author}, royalti {skill.fee} ₡ sekali per pengguna.",
        "",
        f"Dibandingkan dengan `{experiment.as_posix()}` pada skenario dan seed yang sama. A aturan tetap, B bertanya ke "
        "LLM tiap hari, C rencana LLM sampai tujuh hari.",
        "",
        "| Skenario | Skor A | Skor B | Skor C | Skor skill | Terburuk A | Terburuk C | Terburuk skill |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for scenario in sorted({r["scenario"] for r in rows}):
        mine = [r for r in rows if r["scenario"] == scenario]
        name = f"{scenario} (tempat penemuan)" if mine[0]["discovery"] else f"{scenario} (skenario lain)"
        columns = ("score_A", "score_B", "score_C", "score_skill", "worst_A", "worst_C", "worst_skill")
        lines.append(f"| {name} | " + " | ".join(f"{median(r[c] for r in mine):g}" for c in columns) + " |")
    lines += [
        "",
        "Angka adalah median lima seed.",
        "",
        "## Penghematan energi terhadap C",
        "",
        "| Komponen | Æ |",
        "|---|---:|",
        f"| Biaya C untuk {len(rows)} dunia | {sum(s.comparator_ae for s in book.savings)} |",
        f"| Biaya skill di dunia yang sama | {sum(s.actual_ae for s in book.savings)} |",
        f"| Riset, validasi dan pemeliharaan langsung | {book.research_ae + book.validation_ae + book.maintenance_ae} |",
        f"| **Hasil bersih** | **{book.net_ae}** |",
        "",
        "Riset langsung nol karena aturan ini ditulis tangan dan diuji tanpa LLM. Bila seluruh biaya eksperimen "
        f"pembanding ({burden} Æ) dibebankan ke skill ini, hasil bersihnya {book.net_ae - burden} Æ dan baru impas "
        f"setelah {-(-burden // int(per_world))} dunia.",
        "",
        "Skill hanya dipakai selama prasyaratnya berlaku. Di luar itu keputusan kembali ke LLM atau aturan tetap.",
        "",
    ]
    return "\n".join(lines)


def render_stories(manifest: RunManifest, events: list[Event]) -> str:
    names = {h.agent_id: h.name for h in manifest.scenario.households}
    written = [e.payload for e in events if e.kind == "memory_written" and e.payload["story_id"]]
    if not written:
        return "run ini tidak memiliki cerita"
    lines = []
    for story_id in sorted({m["story_id"] for m in written}):
        chain = sorted((m for m in written if m["story_id"] == story_id), key=lambda m: m["generation"])
        original = StoryClaims.model_validate(chain[0]["claims"])
        lines += [
            f"Cerita {story_id}, kejadian asli {chain[0]['source_event_ids'][0]}",
            f"Rekaman asli: {tell(original)}",
            "",
            "| Generasi | Pemegang | Versi cerita | Kesetiaan | Berubah |",
            "|---:|---|---|---:|---|",
        ]
        for m in chain:
            kept, changed = fidelity(original, StoryClaims.model_validate(m["claims"]))
            lines.append(
                f"| {m['generation']} | {names[m['owner']]} | {m['text']} | {kept}% | {', '.join(changed) or '-'} |"
            )
        lines.append("")
    return "\n".join(lines)
