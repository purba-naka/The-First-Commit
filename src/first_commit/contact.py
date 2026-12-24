from __future__ import annotations

import csv
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from statistics import median
from typing import Any

from .channel import Channel, run_pair
from .chronos import Engine
from .clock import Clock
from .dialect import SLOTS, similarity
from .fork import create_fork, origin_from_run
from .models import Event, RunConfig, SpeechSpec, Strict
from .runs import DB_NAME, create_run, open_store, reopen
from .scenario import load_scenario
from .timelines import Hypothesis, rule_diff

SPLIT_DAY = 29
CONTACT_DAY = 119
END_DAY = 182
RECENT = 60
ROLES = {
    "tutup": ("tutup", "tutup"),
    "murah-membuka": ("pembuka", "penjawab"),
    "mahal-membuka": ("penjawab", "pembuka"),
}
ROLE_TEXT = {
    "tutup": "kontrol tanpa kontak",
    "murah-membuka": "kota murah menulis lebih dulu",
    "mahal-membuka": "kota mahal menulis lebih dulu",
}
CONCEPTS = {
    "minta": "minta", "kabar": "kabar", "food": "pangan", "water": "air",
    1: "satu", 2: "dua", 3: "tiga", 4: "empat", 5: "lima", 6: "enam", 7: "tujuh",
}
HYPOTHESES = [
    Hypothesis(
        name="hemat",
        text="Selama terpisah, kota berbahasa mahal memakai lebih sedikit token per maksud yang dipahami, termasuk "
        "koreksi, di minimal 80% seed.",
        threshold=80,
    ),
    Hypothesis(
        name="salah",
        text="Selama terpisah, kota berbahasa mahal lebih sering salah paham pada ucapan pertama di minimal 60% seed.",
        threshold=60,
    ),
    Hypothesis(
        name="dialek",
        text="Kamus kedua kota lebih mirip setelah kontak daripada pada kontrol di minimal 60% pasangan.",
        threshold=60,
    ),
    Hypothesis(
        name="kerja sama",
        text="Kontak menaikkan skor gabungan kedua kota minimal 3 dibanding kontrol di minimal 60% pasangan.",
        threshold=60,
    ),
]


class ContactDesign(Strict):
    experiment_id: str
    created_at: str
    scenario: str
    seeds: list[int]
    energy_ae: int
    split_day: int
    contact_day: int
    end_day: int
    hypotheses: list[Hypothesis]

    @property
    def window(self) -> int:
        return self.end_day - self.contact_day


def create_contact_design(
    root: Path,
    seeds: list[int],
    clock: Clock,
    energy_ae: int = 80_000,
    days: tuple[int, int, int] = (SPLIT_DAY, CONTACT_DAY, END_DAY),
) -> tuple[Path, ContactDesign]:
    now = clock.utcnow()
    design = ContactDesign(
        experiment_id=f"kontak-{now:%Y%m%dT%H%M%S}-fixture",
        created_at=now.isoformat(),
        scenario="pasar_fajar_kontak",
        seeds=seeds,
        energy_ae=energy_ae,
        split_day=days[0],
        contact_day=days[1],
        end_day=days[2],
        hypotheses=HYPOTHESES,
    )
    path = root / design.experiment_id
    path.mkdir(parents=True)
    (path / "experiment.json").write_text(design.model_dump_json(indent=2) + "\n", encoding="utf-8", newline="\n")
    return path, design


def dictionary(events: list[Event]) -> dict[Any, str]:
    heard = [e.payload for e in events if e.kind == "words_heard" and e.payload["understood"] and not e.payload["retry"]]
    forms: dict[Any, Counter] = {}
    for p in heard[-RECENT:]:
        parts = p["text"].split()
        if len(parts) == len(SLOTS):
            for slot, word in zip(SLOTS, parts):
                forms.setdefault(p["intent"][slot], Counter())[word] += 1
    return {value: min(seen, key=lambda w: (-seen[w], w)) for value, seen in forms.items()}


def distance(a: dict[Any, str], b: dict[Any, str]) -> float | None:
    shared = a.keys() & b.keys()
    return round(sum(1 - similarity(a[v], b[v]) for v in shared) / len(shared), 3) if shared else None


def measure_talk(events: list[Event]) -> dict[str, Any]:
    spoken = [e.payload for e in events if e.kind == "words_spoken"]
    heard = [e.payload for e in events if e.kind == "words_heard"]
    first = [p for p in heard if not p["retry"]]
    understood = sum(p["understood"] for p in heard)
    tokens = sum(p["tokens"] for p in spoken)
    correction = sum(p["tokens"] for p in spoken if p["retry"])
    met = Counter(e.payload["agent_id"] for e in events if e.kind == "consumed" and e.payload["met"])
    folk = {e.payload["agent_id"] for e in events if e.kind == "consumed"}
    return {
        "intents": sum(not p["retry"] for p in spoken),
        "understood": understood,
        "first_try_percent": round(100 * sum(p["understood"] for p in first) / len(first), 1) if first else None,
        "tokens": tokens,
        "correction_tokens": correction,
        "tokens_per_intent": round(tokens / understood, 2) if understood else None,
        "unspoken": sum(p["outcome"] == "budget_denied" for p in spoken),
        "talk_ae": sum(p["cost_ae"] for p in spoken + heard),
        "score": sum(met.values()),
        "worst_household": min((met[a] for a in folk), default=0),
    }


def match_letters(sender: list[Event], reader: list[Event]) -> list[dict[str, Any]]:
    read = {e.payload["message_id"]: e for e in reader if e.kind == "letter_read"}
    rows = []
    for e in sender:
        if e.kind != "letter_sent":
            continue
        p, answer = e.payload, read.get(e.payload["message_id"])
        rows.append(
            {
                "message_id": p["message_id"],
                "sent_day": e.day,
                "read_day": answer.day if answer else None,
                "text": answer.payload["text"] if answer else None,
                "tokens": p["tokens"],
                "intent": p["intent"],
                "meaning": answer.payload["meaning"] if answer else None,
                "correct": bool(answer) and answer.payload["meaning"] == p["intent"],
            }
        )
    return rows


def _between(events: list[Event], after: int, until: int) -> list[Event]:
    return [e for e in events if after < e.day <= until]


def _events(path: Path, clock: Clock) -> list[Event]:
    store = open_store(path, clock)
    try:
        return store.events()
    finally:
        store.close()


def _branch(runs: Path, parent: Path, name: str, day: int, changes: dict[str, Any], clock: Clock) -> Engine:
    if (runs / name / DB_NAME).is_file():
        return reopen(runs / name, clock)
    return create_fork(runs, origin_from_run(parent, day, clock), changes, clock, run_id=name)[1]


def _grow_pair(runs: Path, base: str, design: ContactDesign, seed: int, clock: Clock) -> tuple[Path, Path]:
    ancestor = runs / f"{base}-leluhur"
    if not (ancestor / DB_NAME).is_file():
        scenario = load_scenario(design.scenario)
        config = RunConfig(
            seed=seed, days=design.end_day, policy="idle", energy_ae=design.energy_ae, speech=SpeechSpec()
        )
        create_run(runs, scenario, config, [], clock, run_id=ancestor.name)[1].close()
    engine = reopen(ancestor, clock)
    engine.run_until(design.split_day)
    engine.close()
    for cost, changes in (("murah", {}), ("mahal", {"speech.cost": "mahal"})):
        engine = _branch(runs, ancestor, f"{base}-{cost}", design.split_day, changes, clock)
        engine.run_until(design.contact_day)
        engine.close()
    return runs / f"{base}-murah", runs / f"{base}-mahal"


def run_contact(path: Path, clock: Clock, log: Callable[[str], None] = print) -> list[dict[str, Any]]:
    design = ContactDesign.model_validate_json((path / "experiment.json").read_text(encoding="utf-8"))
    runs, day = path / "runs", design.contact_day
    rows, talks, showcase = [], [], {}
    for seed in design.seeds:
        base = f"{design.experiment_id}-s{seed}"
        pair = _grow_pair(runs, base, design, seed, clock)
        alone = [_events(p, clock) for p in pair]
        words = {"sebelum": [dictionary(events) for events in alone]}
        for cost, events in zip(("murah", "mahal"), alone):
            talks.append({"seed": seed, "city": cost, **measure_talk(events)})
        control: list[dict[str, Any]] = []
        for role, sides in ROLES.items():
            names = [f"{base}-{role}-{cost}" for cost in ("murah", "mahal")]
            changes = [{"speech.contact": side} for side in sides]
            engines = [_branch(runs, p, n, day, c, clock) for p, n, c in zip(pair, names, changes)]
            if role == "tutup":
                for engine in engines:
                    engine.run_until()
            else:
                channel = Channel(runs / f"{base}-{role}.sqlite")
                run_pair(*engines, channel)
                channel.close()
            manifests, streams = [e.manifest for e in engines], [e.store.events() for e in engines]
            for engine in engines:
                engine.close()
            words[role] = [dictionary(events) for events in streams]
            letters = [match_letters(streams[0], streams[1]), match_letters(streams[1], streams[0])]
            for index, cost in enumerate(("murah", "mahal")):
                before = measure_talk(_between(alone[index], day - design.window, day))
                now = measure_talk(streams[index])
                if role == "tutup":
                    control.append({"manifest": manifests[index], "now": now})
                base_line = control[index]["now"]
                rules = rule_diff(control[index]["manifest"], manifests[index])
                if set(rules) - {"speech.contact"}:
                    raise ValueError(f"{names[index]} berbeda dari kontrol pada {', '.join(rules)}")
                rows.append(
                    {
                        "seed": seed,
                        "role": role,
                        "city": cost,
                        **now,
                        "score_change": now["score"] - before["score"],
                        "score_vs_control": now["score"] - base_line["score"],
                        "tokens_vs_control": now["tokens"] - base_line["tokens"],
                        "distance_before": distance(*words["sebelum"]),
                        "distance": distance(*words[role]),
                        "letters_sent": len(letters[index]),
                        "letters_read": sum(r["read_day"] is not None for r in letters[index]),
                        "letters_understood": sum(r["correct"] for r in letters[index]),
                        "world_id": manifests[index].world_id,
                        "parent_id": manifests[index].parent_id,
                    }
                )
            mine = rows[-2:]
            log(
                f"s{seed} {role:<14} skor {mine[0]['score']}+{mine[1]['score']}  jarak kamus {mine[0]['distance']}  "
                f"surat dipahami {sum(r['letters_understood'] for r in mine)}/{sum(r['letters_read'] for r in mine)}"
            )
            if role == "murah-membuka" and "letters" not in showcase:
                showcase = {"seed": seed, "letters": letters}
        showcase.setdefault("words", words)
    for name, table in (("comparisons.csv", rows), ("isolation.csv", talks)):
        with (path / name).open("w", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=list(table[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(table)
    (path / "decision.md").write_text(render_contact(design, talks, rows), encoding="utf-8", newline="\n")
    (path / "transcript.md").write_text(render_transcript(showcase), encoding="utf-8", newline="\n")
    (path / "dictionary.md").write_text(render_dictionary(showcase), encoding="utf-8", newline="\n")
    return rows


def _spread(values: list[Any]) -> str:
    known = [v for v in values if v is not None]
    return f"{median(known):g} ({min(known):g} sampai {max(known):g})" if known else "N/A"


def _verdicts(design: ContactDesign, talks: list[dict[str, Any]], rows: list[dict[str, Any]]) -> list[str]:
    talk = {(t["seed"], t["city"]): t for t in talks}
    pairs = [(seed, role) for seed in design.seeds for role in ROLES if role != "tutup"]
    row = {(r["seed"], r["role"], r["city"]): r for r in rows}

    def seeds(holds: Callable[[dict[str, Any], dict[str, Any]], bool]) -> float:
        return 100 * sum(holds(talk[s, "murah"], talk[s, "mahal"]) for s in design.seeds) / len(design.seeds)

    def gain(seed: int, role: str) -> int:
        return sum(row[seed, role, city]["score_vs_control"] for city in ("murah", "mahal"))

    closer = sum(row[s, role, "murah"]["distance"] < row[s, "tutup", "murah"]["distance"] for s, role in pairs)
    helped = sum(gain(*pair) >= 3 for pair in pairs)
    found = {
        "hemat": seeds(lambda cheap, dear: dear["tokens_per_intent"] < cheap["tokens_per_intent"]),
        "salah": seeds(lambda cheap, dear: dear["first_try_percent"] < cheap["first_try_percent"]),
        "dialek": 100 * closer / len(pairs),
        "kerja sama": 100 * helped / len(pairs),
    }
    return [
        f"- **{'Terpenuhi' if found[h.name] >= h.threshold else 'Tidak terpenuhi'}** · {h.text} Hasil: "
        f"{found[h.name]:g}%."
        for h in design.hypotheses
    ]


def render_contact(design: ContactDesign, talks: list[dict[str, Any]], rows: list[dict[str, Any]]) -> str:
    lines = [
        f"# Kontak pertama · {design.experiment_id}",
        "",
        "Hasil fixture. Cara warga menyingkat dan menafsirkan kata berasal dari rumus buatan tangan, jadi angka ini "
        "menguji kanal dan ukuran, bukan bahasa ciptaan LLM.",
        "",
        f"Satu leluhur hidup {design.split_day} hari, lalu bercabang menjadi kota berbahasa murah dan mahal yang terpisah "
        f"{design.contact_day - design.split_day} hari. Setelah itu tiap pasangan disalin tiga kali: tanpa kontak, kota "
        f"murah menulis dulu, dan kota mahal menulis dulu, selama {design.window} hari. Setiap kota punya {design.energy_ae} Æ. "
        "Pasar tidak dipakai, jadi barang hanya berpindah lewat permintaan yang dipahami.",
        "",
        "Hipotesis dan ambang ditulis di experiment.json sebelum run.",
        "",
        "## Hipotesis",
        "",
        *_verdicts(design, talks, rows),
        "",
        "## Selama terpisah",
        "",
        "| Kota | Maksud | Dipahami pada ucapan pertama % | Token per maksud dipahami | Token koreksi | Tak terucap karena energi | Biaya Æ |",
        "|---|---|---|---|---|---|---|",
    ]
    columns = ("intents", "first_try_percent", "tokens_per_intent", "correction_tokens", "unspoken", "talk_ae")
    for city in ("murah", "mahal"):
        mine = [t for t in talks if t["city"] == city]
        lines.append(f"| {city} | {' | '.join(_spread([t[c] for t in mine]) for c in columns)} |")
    lines += [
        "",
        "## Masa kontak",
        "",
        "| Kelompok | Kota | Skor | Selisih dari kontrol | Token per maksud dipahami | Tak terucap karena energi | Jarak kamus | Surat dipahami dari yang dibaca |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for role in ROLES:
        for city in ("murah", "mahal"):
            mine = [r for r in rows if r["role"] == role and r["city"] == city]
            read, right = sum(r["letters_read"] for r in mine), sum(r["letters_understood"] for r in mine)
            cells = [_spread([r[c] for r in mine]) for c in ("score", "score_vs_control", "tokens_per_intent", "unspoken", "distance")]
            lines.append(f"| {ROLE_TEXT[role]} | {city} | {' | '.join(cells)} | {f'{right}/{read}' if read else '-'} |")
    best = 10 * design.window
    before = _spread([r["distance_before"] for r in rows if r["role"] == "tutup" and r["city"] == "murah"])
    lines += [
        "",
        f"Skor tertinggi yang mungkin {best} per kota. Jarak kamus sebelum kontak {before}. Nol berarti kata kedua kota "
        "sama persis.",
        "",
        "Perlakuan dan kontrol hanya berbeda pada `speech.contact`. Pasokan, harga token dan versi penutur contoh sama.",
        "",
        "Lima seed adalah eksplorasi, bukan bukti statistik.",
        "",
    ]
    return "\n".join(lines)


def _say(meaning: dict[str, Any] | None) -> str:
    return " ".join(CONCEPTS[meaning[slot]] for slot in SLOTS) if meaning else "tidak dipahami"


def render_transcript(showcase: dict[str, Any]) -> str:
    lines = [f"# Transkrip surat · seed {showcase['seed']}, kota murah menulis lebih dulu", ""]
    for city, letters in zip(("murah", "mahal"), showcase["letters"]):
        lines += [f"## Dari kota {city}", "", "| Ditulis | Dibaca | Teks | Maksud penulis | Tafsir pembaca |", "|---|---|---|---|---|"]
        for r in letters:
            read = "belum sampai" if r["read_day"] is None else f"hari {r['read_day']}"
            told = f"`{r['text']}`" if r["text"] else "-"
            mark = _say(r["meaning"]) if r["read_day"] else "-"
            lines.append(f"| hari {r['sent_day']} | {read} | {told} | {_say(r['intent'])} | {mark} |")
        lines.append("")
    return "\n".join(lines)


def render_dictionary(showcase: dict[str, Any]) -> str:
    words = showcase["words"]
    heads = [f"{city}, {stage}" for stage in ("sebelum", "tutup", "murah-membuka") for city in ("murah", "mahal")]
    lines = [
        f"# Kamus · seed {showcase['seed']}",
        "",
        "Bentuk yang paling sering dipahami pada 60 ucapan terakhir. `sebelum` berarti akhir masa terpisah.",
        "",
        "| Arti | " + " | ".join(heads) + " |",
        "|---|" + "---|" * len(heads),
    ]
    tables = [words[stage][i] for stage in ("sebelum", "tutup", "murah-membuka") for i in (0, 1)]
    for value, name in CONCEPTS.items():
        if any(value in t for t in tables):
            lines.append(f"| {name} | " + " | ".join(t.get(value, "-") for t in tables) + " |")
    return "\n".join(lines) + "\n"
