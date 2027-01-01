"""Membaca hasil 06A. python experiments/penalaran-06a/baca.py DATA. Hanya membaca, tidak menampilkan teks agent."""

from __future__ import annotations

import json
import random
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean, median

from jalankan import WAYS, chosen

from first_commit.foresee import foresee
from first_commit.psyche import DecisionRefused, parse_decision
from first_commit.worlds.natural_prompt import RULES_OF_PROMPT


def read(text: str | None, rules: str) -> tuple[dict | None, str | None, int | None]:
    """Tindakan, sebab tidak sah, dan panjang coretan."""
    try:
        content = json.loads(json.loads(text)["choices"][0]["message"]["content"])
        check = content.pop("check", None)
        decision = parse_decision(json.dumps(content), rules)
    except DecisionRefused as refused:
        return None, str(refused), None
    except (ValueError, KeyError, TypeError, IndexError, AttributeError):
        return None, "bukan_json", None
    return decision.action.model_dump(mode="json"), None, len(check) if isinstance(check, str) else None


def share(part: int, whole: int) -> str:
    return f"{part}/{whole} = {part / whole:.1%}" if whole else "0/0"


def main() -> None:
    data = Path(sys.argv[1])
    cases = {case["id"]: case for case in chosen(data / "masukan")}
    db = sqlite3.connect(f"{(data / 'penalaran-06a/hasil.sqlite').resolve().as_uri()}?mode=ro", uri=True)
    rows = db.execute("SELECT situation, way, repeat, outcome, reason, cost, seconds, usage, reply FROM calls WHERE way IN (?, ?, ?)", WAYS).fetchall()
    answers = []
    for name, way, _, outcome, why, cost, seconds, usage, reply in rows:
        if outcome in ("rate_limited", "unavailable"):
            continue
        case = cases[name]
        action, bad, length = read(reply, RULES_OF_PROMPT[case["rules"]]) if outcome == "ok" else (None, why or outcome, None)
        problem = action and foresee(case["obs"], action)
        answers.append({"case": name, "group": case["group"], "way": way, "action": action, "bad": bad, "problem": problem, "cost": cost, "seconds": seconds, "usage": json.loads(usage) if usage else {}, "length": length})
    rates: dict[str, dict[str, float]] = defaultdict(dict)
    for way in WAYS:
        mine = [a for a in answers if a["way"] == way]
        valid = [a for a in mine if a["action"]]
        main_group = [a for a in valid if a["group"] != "acak"]
        print(f"\n== {way}: {len(mine)} jawaban")
        print("sah", share(len(valid), len(mine)), dict(Counter(a["bad"] for a in mine if a["bad"])))
        print("UTAMA pasti gagal", share(sum(bool(a["problem"]) for a in main_group), len(main_group)))
        for group in ("rencana", "gabungan", "acak"):
            part = [a for a in valid if a["group"] == group]
            print(f"  {group}", share(sum(bool(a["problem"]) for a in part), len(part)), dict(Counter(a["problem"].reason for a in part if a["problem"])))
        plans = [a for a in valid if a["action"]["kind"] == "set_plan"]
        print("rencana yang pasti gagal", share(sum(bool(a["problem"]) for a in plans), len(plans)))
        print("tindakan", Counter(a["action"]["kind"] for a in valid).most_common())
        print("biaya", round(mean(a["cost"] for a in mine if a["cost"])), "detik", round(median(a["seconds"] for a in mine), 1), {k: round(mean(a["usage"].get(k, 0) for a in mine)) for k in ("input_tokens", "cached_input_tokens", "output_tokens", "reasoning_tokens")})
        if way == "coretan":
            lengths = [a["length"] or 0 for a in valid]
            print("panjang coretan", round(median(lengths)), "lebih dari 300:", sum(n > 300 for n in lengths), "tidak ada:", sum(not n for n in lengths))
        for name in {a["case"] for a in main_group}:
            found = [bool(a["problem"]) for a in main_group if a["case"] == name]
            rates[way][name] = sum(found) / len(found)
    rng = random.Random(1)
    for way in WAYS[1:]:
        both = sorted(set(rates["biasa"]) & set(rates[way]))
        gaps = [rates[way][name] - rates["biasa"][name] for name in both]
        draws = sorted(mean(rng.choices(gaps, k=len(gaps))) for _ in range(10_000))
        print(f"\n{way} dikurangi biasa, per situasi ({len(both)}): {mean(gaps):+.1%}, rentang 95% {draws[250]:+.1%} sampai {draws[9749]:+.1%}; lebih baik {sum(g < 0 for g in gaps)}, lebih buruk {sum(g > 0 for g in gaps)}")


if __name__ == "__main__":
    main()
