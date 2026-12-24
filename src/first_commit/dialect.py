from __future__ import annotations

from typing import Any

from .rng import SplitMix64

SLOTS = ("act", "qty", "item")
WORDS: dict[str, dict[Any, str]] = {
    "act": {"minta": "minta", "kabar": "kabar"},
    "qty": dict(enumerate(("satu", "dua", "tiga", "empat", "lima", "enam", "tujuh"), 1)),
    "item": {"food": "pangan", "water": "air"},
}
CHANGE_PERCENT = {"murah": 5, "mahal": 35}
VOWELS = "aiueo"
RECOGNISED = 0.3


def similarity(a: str, b: str) -> float:
    row = [0] * (len(b) + 1)
    for x in a:
        before = 0
        for i, y in enumerate(b, 1):
            kept = row[i]
            row[i] = before + 1 if x == y else max(row[i], row[i - 1])
            before = kept
    return 2 * row[-1] / (len(a) + len(b)) if a or b else 1.0


def lexicon(examples: list[dict[str, Any]]) -> dict[str, dict[Any, str]]:
    words = {slot: dict(base) for slot, base in WORDS.items()}
    for example in examples:
        parts = example["text"].split()
        if len(parts) != len(SLOTS) or not example["understood"]:
            continue
        for slot, word in zip(SLOTS, parts):
            value = example["meaning"][slot]
            if example["origin"] == "sini" or len(word) < len(words[slot][value]):
                words[slot][value] = word
    return words


def reshape(word: str, cost: str, rng: SplitMix64) -> str:
    pick, vowels = rng.next(), [i for i, letter in enumerate(word) if letter in VOWELS]
    if cost == "murah" and vowels and pick % 2:
        at = vowels[rng.next() % len(vowels)]
        return word[:at] + VOWELS[rng.next() % len(VOWELS)] + word[at + 1 :]
    if len(word) < 2:
        return word
    at = 1 + rng.next() % (len(word) - 1)
    return word[:at] + word[at + 1 :]


def speak(context: dict[str, Any], rng: SplitMix64) -> str:
    intent = context["intent"]
    if context["retry"]:
        return " ".join(WORDS[slot][intent[slot]] for slot in SLOTS)
    known = lexicon(context["examples"])
    words = [known[slot][intent[slot]] for slot in SLOTS]
    if rng.next() % 100 < CHANGE_PERCENT[context["cost"]]:
        at = rng.next() % len(words)
        words[at] = reshape(words[at], context["cost"], rng)
    return " ".join(words)


def _recognise(word: str, known: dict[Any, str], base: dict[Any, str], rng: SplitMix64) -> Any:
    scores = {
        value: 3.0 if word == form else 2.0 if word == base[value] else max(similarity(word, form), similarity(word, base[value]))
        for value, form in known.items()
    }
    best = max(scores.values())
    if best < RECOGNISED:
        return None
    ties = [value for value, score in scores.items() if score == best]
    return ties[rng.next() % len(ties)]


def understand(context: dict[str, Any], rng: SplitMix64) -> dict[str, Any] | None:
    parts, known = context["text"].split(), lexicon(context["examples"])
    if len(parts) != len(SLOTS):
        return None
    meaning = {slot: _recognise(word, known[slot], WORDS[slot], rng) for slot, word in zip(SLOTS, parts)}
    return None if None in meaning.values() else meaning
