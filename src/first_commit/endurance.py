from __future__ import annotations

import csv
from collections import Counter, defaultdict
from collections.abc import Callable
from pathlib import Path
from statistics import mean, median
from typing import Any

from .clock import Clock
from .fork import create_fork, origin_from_run
from .models import ConsultantSpec, Event, Intervention, RunConfig, SpeechSpec, Strict, SunSpec
from .runs import DB_NAME, create_run, open_store, reopen
from .scenario import load_scenario
from .timelines import Hypothesis, first_difference, rule_diff

SCENARIO = "pasar_fajar_ketahanan"
BASE_DAYS = 30
SHOCK_DAYS = 30
RECOVERY_DAYS = 30
THRESHOLD_PERCENT = 80
STREAK = 3
SEASONS = {"dasar": (0, 30), "perlakuan": (30, 60), "pemulihan": (60, 90)}
CITIES: dict[str, dict[str, Any]] = {
    "pasar": {
        "strategy": "planned",
        "fixture_policy": "planner",
        "hiring": "trust",
        "consultants": {"h01": ConsultantSpec(ask=3, policy="planner"), "h06": ConsultantSpec(ask=3, policy="planner")},
        "memory": True,
        "sun": SunSpec(daily_ae=90, start_ae=1_000),
        "energy_ae": 200_000,
    },
    "bicara": {
        "policy": "idle",
        "speech": SpeechSpec(cost="mahal"),
        "sun": SunSpec(daily_ae=70, start_ae=1_000),
        "energy_ae": 200_000,
    },
}
CITY_TEXT = {
    "pasar": "AI menyusun rencana dan jasa, pasar serta rencana cadangan berjalan dengan aturan",
    "bicara": "barang hanya berpindah lewat permintaan yang diucapkan dan dipahami AI",
}


def _shock(kind: str, **options: Any) -> dict[str, Any]:
    name = f"{kind}-{BASE_DAYS + 1}"
    spec = Intervention(intervention_id=name, author="eksperimen", kind=kind, from_day=BASE_DAYS + 1, **options)
    return {"interventions": [spec.model_dump(mode="json")]}


TREATMENTS: dict[str, dict[str, Any]] = {
    "kontrol": {},
    "krisis energi": _shock("krisis_energi", days=SHOCK_DAYS, percent=80),
    "hening": _shock("hening", days=SHOCK_DAYS),
    "matahari padam": _shock("matahari_padam"),
    "harga tiga kali": {"token_price_percent": 300},
    "model lain": {"fixture_policy": "bidder"},
    "lupa separuh": _shock("lupa", percent=50),
}
ONLY = {"model lain": "pasar", "lupa separuh": "bicara"}
TREATMENT_TEXT = {
    "kontrol": "tanpa perubahan",
    "krisis energi": "jatah baru turun 80% pada hari 31 sampai 60",
    "hening": "tidak ada kiriman berbayar pada hari 31 sampai 60",
    "matahari padam": "tidak ada kiriman berbayar sejak hari 31",
    "harga tiga kali": "biaya berpikir tiga kali lipat sejak hari 31",
    "model lain": "AI contoh diganti penawar harga tinggi sejak hari 31",
    "lupa separuh": "separuh ingatan bahasa hilang pada hari 31",
}
HYPOTHESES = [
    Hypothesis(
        name="pasar bertahan",
        text="Setelah matahari padam, layanan kota pasar tidak pernah turun di bawah 80% kontrol selama tiga hari "
        "berturut-turut di minimal 80% seed.",
        threshold=80,
    ),
    Hypothesis(
        name="bicara runtuh",
        text="Setelah hening dimulai, layanan kota bicara turun di bawah batas itu dalam 14 hari di minimal 80% seed.",
        threshold=80,
    ),
    Hypothesis(
        name="pulih",
        text="Setelah hening berakhir, kota bicara kembali ke minimal 80% kontrol selama tiga hari berturut-turut dalam "
        "14 hari di minimal 80% seed.",
        threshold=80,
    ),
    Hypothesis(
        name="berkurang lebih ringan daripada berhenti",
        text="Di kota bicara, skor masa perlakuan pada krisis energi lebih tinggi daripada hening di minimal 80% seed.",
        threshold=80,
    ),
]


class EnduranceDesign(Strict):
    experiment_id: str
    created_at: str
    scenario: str
    seeds: list[int]
    cities: dict[str, RunConfig]
    treatments: dict[str, dict[str, Any]]
    hypotheses: list[Hypothesis]


def create_endurance_design(root: Path, seeds: list[int], clock: Clock) -> tuple[Path, EnduranceDesign]:
    now, days = clock.utcnow(), load_scenario(SCENARIO).days
    design = EnduranceDesign(
        experiment_id=f"ketahanan-{now:%Y%m%dT%H%M%S}-fixture",
        created_at=now.isoformat(),
        scenario=SCENARIO,
        seeds=seeds,
        cities={name: RunConfig(days=days, **options) for name, options in CITIES.items()},
        treatments=TREATMENTS,
        hypotheses=HYPOTHESES,
    )
    path = root / design.experiment_id
    path.mkdir(parents=True)
    (path / "experiment.json").write_text(design.model_dump_json(indent=2) + "\n", encoding="utf-8", newline="\n")
    return path, design


def daily_service(events: list[Event]) -> dict[int, int]:
    return {e.day: e.payload["score"] for e in events if e.kind == "day_closed"}


def _below(control: int, treated: int, population: int) -> bool:
    if not control:
        return 100 * (control - treated) > (100 - THRESHOLD_PERCENT) * population
    return 100 * treated < THRESHOLD_PERCENT * control


def _first_streak(days: list[int], holds: Callable[[int], bool]) -> int | None:
    run = 0
    for day in days:
        run = run + 1 if holds(day) else 0
        if run == STREAK:
            return day - STREAK + 1
    return None


def breakdown_day(control: dict[int, int], treated: dict[int, int], population: int, after: int) -> int | None:
    days = sorted(d for d in control.keys() & treated.keys() if d > after)
    return _first_streak(days, lambda d: _below(control[d], treated[d], population))


def recovery_day(control: dict[int, int], treated: dict[int, int], population: int, after: int) -> int | None:
    days = sorted(d for d in control.keys() & treated.keys() if d > after)
    return _first_streak(days, lambda d: not _below(control[d], treated[d], population))


def last_ai_plan_day(events: list[Event]) -> int | None:
    origin, last = {}, None
    for e in events:
        if e.kind == "decision_made":
            origin[e.payload["plan"]["plan_id"]] = e.payload["plan"]["origin"]
        used = e.payload["plan"]["plan_id"] if e.kind == "decision_made" else e.payload.get("plan_id")
        if e.kind in ("decision_made", "plan_reused") and origin.get(used) in ("fixture", "api"):
            last = e.day
    return last


def measure_season(events: list[Event], after: int, until: int) -> dict[str, Any]:
    part = [e for e in events if after < e.day <= until]
    met = Counter(e.payload["agent_id"] for e in part if e.kind == "consumed" and e.payload["met"])
    folk = {e.payload["agent_id"] for e in part if e.kind == "consumed"}
    denied: dict[int, int] = defaultdict(int)
    for e in part:
        if e.payload.get("outcome") == "budget_denied":
            denied[e.day] += 1
    results = Counter(e.payload["result"] for e in part if e.kind == "contract_settled")
    ages = [e.payload["age_days"] for e in part if e.kind == "plan_reused"]
    attempts = [e.payload for e in part if e.kind == "attempt_recorded"]
    return {
        "score": sum(met.values()),
        "worst_household": min((met[a] for a in folk), default=0),
        "attempts": len(attempts),
        "energy_ae": sum(p["reserved_ae"] if p["cost_ae"] is None else p["cost_ae"] for p in attempts),
        "longest_queue": max(denied.values(), default=0),
        "denied": sum(denied.values()),
        "contracts_paid": results["paid"],
        "contracts_failed": sum(results.values()) - results["paid"] - results["no_bid"],
        "plan_age": round(mean(ages), 2) if ages else None,
        "market_trades": sum(e.kind == "trade_executed" and e.payload["trade_id"][0] == "t" for e in part),
        "asked_trades": sum(e.kind == "trade_executed" and e.payload["trade_id"][0] == "p" for e in part),
        "memories": sum(e.kind == "memory_written" for e in part),
    }


def _events(path: Path, clock: Clock) -> tuple[Any, list[Event]]:
    store = open_store(path, clock)
    try:
        return store.manifest(), store.events()
    finally:
        store.close()


def run_endurance(path: Path, clock: Clock, log: Callable[[str], None] = print) -> list[dict[str, Any]]:
    design = EnduranceDesign.model_validate_json((path / "experiment.json").read_text(encoding="utf-8"))
    runs, scenario, rows, curves = path / "runs", load_scenario(design.scenario), [], []
    for city, config in design.cities.items():
        for seed in design.seeds:
            base = f"{design.experiment_id}-{city}-s{seed}"
            parent = runs / f"{base}-induk"
            if not (parent / DB_NAME).is_file():
                create_run(
                    runs, scenario, config.model_copy(update={"seed": seed}), [], clock, run_id=parent.name
                )[1].close()
            engine = reopen(parent, clock)
            engine.run_until()
            engine.close()
            _, whole = _events(parent, clock)
            before = [e for e in whole if e.day <= BASE_DAYS]
            control: tuple[Any, dict[int, int]] | None = None
            for name, changes in design.treatments.items():
                if ONLY.get(name, city) != city:
                    continue
                child = runs / f"{base}-{name.replace(' ', '-')}"
                if not (child / DB_NAME).is_file():
                    origin = origin_from_run(parent, BASE_DAYS, clock)
                    create_fork(runs, origin, changes, clock, run_id=child.name)[1].close()
                engine = reopen(child, clock)
                engine.run_until()
                engine.close()
                manifest, events = _events(child, clock)
                service = daily_service(events)
                if name == "kontrol":
                    if first_difference([e for e in whole if e.day > BASE_DAYS], events) is not None:
                        raise ValueError(f"{child.name} berbeda dari induknya")
                    control = manifest, service
                population = len(scenario.households)
                broke = breakdown_day(control[1], service, population, BASE_DAYS)
                back = recovery_day(control[1], service, population, max(broke, SEASONS["perlakuan"][1])) if broke else None
                row = {"city": city, "seed": seed, "treatment": name, "breakdown_day": broke, "recovery_day": back}
                row["last_ai_plan_day"] = last_ai_plan_day(before + events)
                for season, (after, until) in SEASONS.items():
                    found = measure_season(before + events, after, until)
                    row |= {f"{season}_{key}": value for key, value in found.items()}
                row["changed"] = " ".join(sorted(rule_diff(control[0], manifest)))
                row |= {"world_id": manifest.world_id, "parent_id": manifest.parent_id}
                rows.append(row)
                curves += [{"city": city, "seed": seed, "treatment": name, "day": d, "score": s} for d, s in service.items()]
                log(
                    f"{city} s{seed} {name:<16} perlakuan {row['perlakuan_score']}  pemulihan {row['pemulihan_score']}  "
                    f"runtuh {broke}  pulih {back}"
                )
    for file_name, table in (("comparisons.csv", rows), ("daily.csv", curves)):
        with (path / file_name).open("w", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=list(table[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(table)
    (path / "decision.md").write_text(render_endurance(design, rows), encoding="utf-8", newline="\n")
    return rows


def _spread(values: list[Any]) -> str:
    known = [v for v in values if v is not None]
    return f"{median(known):g} ({min(known):g} sampai {max(known):g})" if known else "N/A"


def _days(values: list[int | None], missing: str = "tidak pernah") -> str:
    known = [v for v in values if v is not None]
    if not known:
        return missing
    return f"hari {median(known):g} ({len(known)} dari {len(values)} seed)"


def _verdicts(design: EnduranceDesign, rows: list[dict[str, Any]]) -> list[str]:
    by = {(r["city"], r["seed"], r["treatment"]): r for r in rows}
    end = SEASONS["perlakuan"][1]

    def share(holds: Callable[[int], bool]) -> float:
        return 100 * sum(holds(seed) for seed in design.seeds) / len(design.seeds)

    def within(day: int | None, start: int) -> bool:
        return day is not None and day <= start + 14

    found = {
        "pasar bertahan": share(lambda s: by["pasar", s, "matahari padam"]["breakdown_day"] is None),
        "bicara runtuh": share(lambda s: within(by["bicara", s, "hening"]["breakdown_day"], BASE_DAYS)),
        "pulih": share(lambda s: within(by["bicara", s, "hening"]["recovery_day"], end)),
        "berkurang lebih ringan daripada berhenti": share(
            lambda s: by["bicara", s, "krisis energi"]["perlakuan_score"] > by["bicara", s, "hening"]["perlakuan_score"]
        ),
    }
    return [
        f"- **{'Terpenuhi' if found[h.name] >= h.threshold else 'Tidak terpenuhi'}** · {h.text} Hasil: {found[h.name]:g}%."
        for h in design.hypotheses
    ]


def render_endurance(design: EnduranceDesign, rows: list[dict[str, Any]]) -> str:
    lines = [
        f"# Saat matahari padam · {design.experiment_id}",
        "",
        "Hasil fixture. AI di sini adalah kebijakan contoh, jadi angka ini menguji ketahanan mesin dan aturan, bukan "
        "kecerdasan LLM.",
        "",
        "Setiap dunia hidup 30 hari, lalu dicabangkan. Kontrol dan semua perlakuan berasal dari hari 30 yang sama. Krisis "
        "air sepuluh hari terjadi di setiap musim, pada hari yang sama di semua cabang. Runtuh berarti layanan di bawah 80% "
        "kontrol selama tiga hari berturut-turut.",
        "",
        "Hipotesis dan ambang ditulis di experiment.json sebelum run.",
        "",
        "## Hipotesis",
        "",
        *_verdicts(design, rows),
        "",
    ]
    for city in design.cities:
        lines += [
            f"## Kota {city}",
            "",
            f"{CITY_TEXT[city][0].upper()}{CITY_TEXT[city][1:]}.",
            "",
            "| Perlakuan | Skor hari 31 sampai 60 | Skor hari 61 sampai 90 | Rumah terburuk 31 sampai 60 | Runtuh | Pulih |",
            "|---|---|---|---|---|---|",
        ]
        for name in design.treatments:
            mine = [r for r in rows if r["city"] == city and r["treatment"] == name]
            if mine:
                cells = [_spread([r[k] for r in mine]) for k in ("perlakuan_score", "pemulihan_score", "perlakuan_worst_household")]
                broken = [r["recovery_day"] for r in mine if r["breakdown_day"] is not None]
                cells += [_days([r["breakdown_day"] for r in mine]), _days(broken) if broken else "-"]
                lines.append(f"| {name} · {TREATMENT_TEXT[name]} | {' | '.join(cells)} |")
        lines += [
            "",
            "| Perlakuan | Kiriman 31 sampai 60 | Energi Æ 31 sampai 60 | Antrean terpanjang | Kontrak gagal dan dibayar | Umur rencana | Rencana AI terakhir |",
            "|---|---|---|---|---|---|---|",
        ]
        for name in design.treatments:
            mine = [r for r in rows if r["city"] == city and r["treatment"] == name]
            if mine:
                failed, paid = (sum(r[f"perlakuan_contracts_{k}"] for r in mine) for k in ("failed", "paid"))
                cells = [_spread([r[f"perlakuan_{k}"] for r in mine]) for k in ("attempts", "energy_ae", "longest_queue")]
                cells += [f"{failed} dan {paid}" if failed + paid else "N/A"]
                cells += [_spread([r["perlakuan_plan_age"] for r in mine]), _days([r["last_ai_plan_day"] for r in mine], "N/A")]
                lines.append(f"| {name} | {' | '.join(cells)} |")
        lines.append("")
    dark = [r for r in rows if r["treatment"] == "matahari padam"]
    sent = sum(r["perlakuan_attempts"] + r["pemulihan_attempts"] for r in dark)
    lines += ["## Yang tersisa setelah matahari padam", "", f"Kiriman baru sejak hari 31: {sent} di {len(dark)} dunia.", ""]
    lines += ["| Kota | Layanan | Hari 1 sampai 30 | Hari 61 sampai 90 |", "|---|---|---|---|"]
    for city in design.cities:
        mine = [r for r in dark if r["city"] == city]
        for key, text in {
            "score": "kebutuhan terpenuhi",
            "market_trades": "transaksi pasar",
            "asked_trades": "transaksi lewat permintaan",
            "contracts_paid": "kontrak jasa dibayar",
            "memories": "catatan pengalaman",
        }.items():
            pair = [[r[f"{season}_{key}"] for r in mine] for season in ("dasar", "pemulihan")]
            if any(map(any, pair)):
                lines.append(f"| {city} | {text} | {_spread(pair[0])} | {_spread(pair[1])} |")
    lines += ["", "Skor tertinggi yang mungkin 300 per musim. Lima seed adalah eksplorasi, bukan bukti statistik.", ""]
    return "\n".join(lines)
