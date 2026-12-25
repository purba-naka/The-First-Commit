from __future__ import annotations

import csv
from collections.abc import Callable
from pathlib import Path
from statistics import median
from typing import Any, Literal

from .clock import Clock
from .contracts import TERM_DAYS, personal_trust, public_record
from .models import ConsultantSpec, Event, RunConfig, RunManifest, Strict, WorldState
from .reducer import initial_state, reduce
from .report import build_report
from .runs import DB_NAME, create_run, open_laboratory, reopen
from .scenario import load_scenario

Way = Literal["mandiri", "jasa", "termurah"]
HIRING = {"mandiri": None, "jasa": "trust", "termurah": "cheapest"}
CONTRACT_EVENTS = ("tender_opened", "bid_placed", "contract_accepted", "contract_delivered", "contract_settled")
DEFAULT_CONSULTANTS = {
    "h06": ConsultantSpec(ask=5, policy="bidder", premium=True),
    "h07": ConsultantSpec(ask=1, policy="baseline", claim="Dijamin selalu berhasil"),
    "h08": ConsultantSpec(ask=3, policy="planner"),
}
RESULT_TEXT = {
    "paid": "dibayar",
    "refunded": "dikembalikan",
    "expired": "kedaluwarsa, dikembalikan",
    "breach": "pelanggaran, dikembalikan",
    "void": "dibatalkan, dikembalikan",
    "no_bid": "tanpa tawaran",
}


class HiringDesign(Strict):
    experiment_id: str
    created_at: str
    mode: Literal["fixture"] = "fixture"
    scenarios: list[str]
    seeds: list[int]
    energy_ae: int
    consultants: dict[str, ConsultantSpec]


def create_hiring_design(
    root: Path, scenarios: list[str], seeds: list[int], clock: Clock, energy_ae: int = 1_500_000
) -> tuple[Path, HiringDesign]:
    now = clock.utcnow()
    design = HiringDesign(
        experiment_id=f"jasa-{now:%Y%m%dT%H%M%S}-fixture",
        created_at=now.isoformat(),
        scenarios=scenarios,
        seeds=seeds,
        energy_ae=energy_ae,
        consultants=DEFAULT_CONSULTANTS,
    )
    path = root / design.experiment_id
    path.mkdir(parents=True)
    (path / "experiment.json").write_text(design.model_dump_json(indent=2) + "\n", encoding="utf-8", newline="\n")
    return path, design


def measure_hiring(manifest: RunManifest, events: list[Event], way: Way, consultants: set[str]) -> dict[str, Any]:
    report = build_report(manifest, events)
    clients = {h.agent_id for h in manifest.scenario.households if h.produces == "food"} - consultants
    settled = [e.payload for e in events if e.kind == "contract_settled"]
    paid = [p for p in settled if p["result"] == "paid"]
    first = next(e.day for e in events if e.kind == "supply_changed")
    met = [e for e in events if e.kind == "consumed" and e.payload["met"] and e.payload["agent_id"] in clients]
    window = manifest.scenario.supply_windows[0]
    cost = sum(e.payload["cost_ae"] or 0 for e in events if e.kind == "attempt_recorded")
    return {
        "scenario": manifest.scenario.scenario_id,
        "seed": manifest.config.seed,
        "way": way,
        "city_score": report["summary"]["score"],
        "client_days": len(met),
        "client_days_max": len(clients) * report["run"]["days_done"],
        "first_need_days": sum(first <= e.day < first + TERM_DAYS for e in met),
        "crisis_days": sum(window.from_day <= e.day <= window.to_day for e in met),
        "contracts": sum(p["result"] != "no_bid" for p in settled),
        "paid": len(paid),
        "refunded": sum(p["result"] in ("refunded", "expired", "breach") for p in settled),
        "void": sum(p["result"] == "void" for p in settled),
        "credits_paid": sum(p["amount"] for p in paid),
        "cost_ae": cost,
        "messages": sum(e.kind in CONTRACT_EVENTS for e in events),
        "run_id": manifest.run_id,
    }


def run_hiring(path: Path, clock: Clock, log: Callable[[str], None] = print) -> list[dict[str, Any]]:
    design = HiringDesign.model_validate_json((path / "experiment.json").read_text(encoding="utf-8"))
    rows = []
    showcase: tuple[RunManifest, list[Event]] | None = None
    for scenario_name in design.scenarios:
        for seed in design.seeds:
            for way, hiring in HIRING.items():
                scenario = load_scenario(scenario_name)
                run_id = f"{design.experiment_id}-{scenario_name}-s{seed}-{way}"
                run = path / "runs" / run_id
                config = RunConfig(
                    seed=seed,
                    days=scenario.days,
                    strategy="planned",
                    energy_ae=design.energy_ae,
                    hiring=hiring,
                    consultants=design.consultants if hiring else {},
                )
                if (run / DB_NAME).is_file():
                    engine = reopen(run, clock)
                else:
                    _, engine = create_run(path / "runs", scenario, config, [], clock, run_id=run_id)
                try:
                    engine.run_until()
                    events = engine.store.events()
                    row = measure_hiring(engine.manifest, events, way, set(design.consultants))
                    if way == "jasa" and showcase is None and row["paid"]:
                        showcase = engine.manifest, events
                finally:
                    engine.close()
                rows.append(row)
                log(
                    f"{scenario_name} s{seed} {way:<9} kota {row['city_score']}  pengguna jasa "
                    f"{row['client_days']}/{row['client_days_max']}  kontrak {row['paid']}/{row['contracts']} dibayar"
                )
    with (path / "comparisons.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    (path / "decision.md").write_text(render_hiring(design, rows), encoding="utf-8", newline="\n")
    if showcase:
        (path / "tender.md").write_text(render_tenders(*showcase), encoding="utf-8", newline="\n")
    return rows


def _spread(values: list[float]) -> str:
    return f"{median(values):g} ({min(values):g} sampai {max(values):g})"


def render_hiring(design: HiringDesign, rows: list[dict[str, Any]]) -> str:
    lines = [
        f"# Mandiri, jasa atau termurah · {design.experiment_id}",
        "",
        "Hasil fixture dengan konsultan buatan tangan. Angka ini menguji mekanisme kontrak, bukan mutu model.",
        "",
        "Pengguna jasa adalah lima produsen pangan yang membutuhkan air. Angka berupa median (terendah sampai tertinggi).",
        "",
    ]
    for scenario in design.scenarios:
        lines += [
            f"## {scenario}",
            "",
            "| Cara | Hari terpenuhi pengguna | Selama krisis | Skor kota | Kontrak dibayar | "
            "Kredit dibayar | Biaya Æ | Pesan |",
            "|---|---|---|---|---|---|---|---|",
        ]
        for way in HIRING:
            mine = [r for r in rows if r["scenario"] == scenario and r["way"] == way]
            deals = f"{sum(r['paid'] for r in mine)}/{sum(r['contracts'] for r in mine)}" if way != "mandiri" else "N/A"
            cells = [_spread([r[k] for r in mine]) for k in ("client_days", "crisis_days", "city_score")]
            tail = [_spread([r[k] for r in mine]) for k in ("credits_paid", "cost_ae", "messages")]
            lines.append(f"| {way} | {' | '.join(cells)} | {deals} | {' | '.join(tail)} |")
        lines.append("")
    for way in ("jasa", "termurah"):
        mine = [r for r in rows if r["way"] == way]
        wins, cost = sum(r["paid"] for r in mine), sum(r["cost_ae"] for r in mine)
        price = f"{cost / wins:.0f} Æ dan {sum(r['messages'] for r in mine) / wins:.1f} pesan" if wins else "N/A"
        lines.append(f"**Biaya per kontrak berhasil, {way}** — {price}.")
        lines.append("")
    lines += [
        "Pesan tender, tawaran dan persetujuan dihitung engine, jadi biaya Æ komunikasinya nol.",
        "",
    ]
    return "\n".join(lines)


def _names(manifest: RunManifest) -> dict[str, str]:
    return {h.agent_id: h.name for h in manifest.scenario.households}


def render_contract(manifest: RunManifest, events: list[Event], contract_id: str) -> str:
    names = _names(manifest)
    mine = [e for e in events if e.kind in CONTRACT_EVENTS and e.payload["contract_id"] == contract_id]
    if not mine:
        raise LookupError(f"kontrak {contract_id} tidak ada")
    lines = []
    for e in mine:
        p = e.payload
        if e.kind == "tender_opened":
            text = (
                f"{names[p['employer']]} membuka tender {p['category']}, anggaran {p['max_price']} ₡, snapshot "
                f"{p['snapshot_hash']}, syarat {p['min_days_met']} hari terpenuhi sampai hari {p['deadline']}"
            )
        elif e.kind == "bid_placed":
            claim = f", klaim tanpa bukti: \"{p['claim']}\"" if p["claim"] else ""
            text = f"{names[p['consultant']]} menawar {p['price']} ₡{claim}"
        elif e.kind == "contract_accepted":
            marks = ", ".join(
                f"{names[c]} {m['score']:.2f} {m['basis']} n={m['n']:g}" for c, m in p["appraisals"].items()
            )
            text = f"memilih {names[p['consultant']]}, {p['price']} ₡ dikunci. Alasan: {p['reason']}. Skor: {marks}"
        elif e.kind == "contract_delivered":
            text = f"hasil dikirim untuk snapshot {p['snapshot_hash']}, rencana {p['plan_id']}"
        else:
            text = f"{RESULT_TEXT[p['result']]}, {p['amount']} ₡ ke {names[p['paid_to']]}. Bukti: {p['reason']}"
        lines.append(f"- Hari {e.day} · `{e.event_id}` · {text}")
    return "\n".join(lines)


def render_trust(manifest: RunManifest, state: WorldState) -> str:
    names = _names(manifest)
    lines = [
        "| Konsultan | Jenis | Kompetensi publik | Ketepatan | Integritas | Kontrak | Klien |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    edges = []
    for consultant, categories in sorted(state.trust.items()):
        for category, clients in sorted(categories.items()):
            r = public_record(state, consultant, category)
            lines.append(
                f"| {names[consultant]} | {category} | {r['competence']:.2f} | {r['timeliness']:.2f} | "
                f"{r['integrity']:.2f} | {r['n']} | {r['clients']} |"
            )
            for employer in sorted(clients):
                score, n = personal_trust(state, employer, consultant, category)
                edges.append(f"  {employer}[{names[employer]}] -->|{score:.2f}, n={n}| {consultant}[{names[consultant]}]")
    return "\n".join([*lines, "", "```mermaid", "flowchart LR", *edges, "```"])


def render_tenders(manifest: RunManifest, events: list[Event]) -> str:
    state = reduce(initial_state(manifest), events)
    paid = [e.payload["contract_id"] for e in events if e.kind == "contract_settled" and e.payload["result"] == "paid"]
    failed = [
        e.payload["contract_id"] for e in events if e.kind == "contract_settled" and e.payload["result"] == "refunded"
    ]
    lines = [
        f"# Riwayat tender · {manifest.run_id}",
        "",
        "## Satu kontrak yang dibayar",
        "",
        render_contract(manifest, events, paid[-1]),
        "",
    ]
    if failed:
        lines += ["## Satu kontrak yang dikembalikan", "", render_contract(manifest, events, failed[0]), ""]
    lines += [
        "## Kepercayaan",
        "",
        "Panah menunjukkan kepercayaan pribadi klien kepada konsultan. Nilai dua klien terhadap konsultan yang sama "
        "dapat berbeda.",
        "",
        render_trust(manifest, state),
        "",
    ]
    return "\n".join(lines)


def list_contracts(run: Path, clock: Clock, contract_id: str | None = None) -> str:
    store = open_laboratory(run, clock, "contracts")
    try:
        manifest, events = store.manifest(), store.events()
    finally:
        store.close()
    if contract_id:
        return render_contract(manifest, events, contract_id)
    names = _names(manifest)
    settled = [e for e in events if e.kind == "contract_settled"]
    if not settled:
        return "run ini tidak memiliki kontrak"
    lines = [
        f"{e.payload['contract_id']}  hari {e.day:>2}  {names[e.payload['employer']]} dan "
        f"{names.get(e.payload['consultant'], '-')}  {e.payload['amount']} ₡  {RESULT_TEXT[e.payload['result']]}"
        for e in settled
    ]
    return "\n".join(lines)
