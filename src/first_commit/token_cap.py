"""Pagar dunia percobaan: total token, mutu jawaban dan router yang sedang menolak.

Diperiksa sebelum satu hari dibuka, dengan anggapan setiap permintaan hari itu memakai batas terburuknya.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from .aether import Ledger
from .models import Event
from .pricing import PriceVersion
from .worlds.natural_prompt import NATURAL_MAX_OUTPUT

ANSWERED = frozenset({"ok", "invalid", "refused", "filtered"})
TROUBLE = frozenset({"rate_limited", "unavailable", "unknown"})
LEAST_ANSWERS = 50
LEAST_VALID_PERCENT = 80
FIRST_PAUSE = 15 * 60
LONGEST_PAUSE = 6 * 3600
# Lebih besar dari permintaan natural terpenuh di semua versi prompt, dijaga tes. Dipakai saat jendela model jauh lebih luas.
LARGEST_REQUEST = 95_000


@dataclass(frozen=True)
class Tokens:
    counted: int
    doubtful: int

    @property
    def total(self) -> int:
        return self.counted + self.doubtful


def worst_request(price: PriceVersion) -> int:
    if price.tier_max_input_tokens is None:
        raise ValueError(f"{price.model_id} belum punya batas masukan, batas token tidak dapat dijamin")
    return min(price.tier_max_input_tokens, LARGEST_REQUEST) + NATURAL_MAX_OUTPUT


def spent_tokens(ledger: Ledger, run_id: str, price: PriceVersion) -> Tokens:
    """Permintaan yang biayanya belum jelas dihitung sebesar permintaan terburuk, bukan nol."""
    counted, doubtful = ledger.tokens(run_id)
    return Tokens(counted, doubtful * worst_request(price))


def token_hold(used: Tokens, cap: int, needed: int, price: PriceVersion) -> str | None:
    room = needed * worst_request(price)
    if used.total + room <= cap:
        return None
    return f"selesai: batas token, terpakai {used.total} dari {cap}, satu hari lagi bisa memakai sampai {room}"


def quality_hold(events: list[Event]) -> str | None:
    answered = [e.payload for e in events if e.kind == "decision_made" and e.payload["outcome"] in ANSWERED]
    valid = sum(p["valid"] for p in answered)
    if len(answered) < LEAST_ANSWERS or 100 * valid >= LEAST_VALID_PERCENT * len(answered):
        return None
    return f"tertahan: jawaban sah {valid} dari {len(answered)}, di bawah {LEAST_VALID_PERCENT}%"


def trouble_days(events: list[Event]) -> int:
    """Banyaknya hari terakhir berturut-turut yang lebih dari separuh percobaannya digagalkan router."""
    days: dict[int, list[str]] = {}
    for e in events:
        if e.kind == "decision_made" and e.payload["outcome"] in ANSWERED | TROUBLE:
            days.setdefault(e.day, []).append(e.payload["outcome"])
    count = 0
    for _, outcomes in sorted(days.items(), reverse=True):
        if 2 * sum(o in TROUBLE for o in outcomes) <= len(outcomes):
            break
        count += 1
    return count


def trouble_pause(events: list[Event], closed_at: datetime, now: datetime) -> float:
    count = trouble_days(events)
    if not count:
        return 0.0
    wait = min(FIRST_PAUSE * 2 ** min(count - 1, 10), LONGEST_PAUSE)
    return max(0.0, wait - (now - closed_at).total_seconds())
