from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path
from typing import Any

from .aether import Ledger, LedgerError
from .clock import Clock
from .models import Event

UNKNOWN = "tidak diketahui"


def _known(payload: dict[str, Any]) -> tuple[int, int]:
    return payload["cost_ae"] or 0, payload["reserved_ae"] if payload["billing_status"] == "unknown" else 0


def at_decision(events: Iterable[Event]) -> dict[str, int]:
    found = [_known(e.payload) for e in events if e.kind == "attempt_recorded"]
    return {"final_ae": sum(f for f, _ in found), "held_ae": sum(h for _, h in found)}


def billing_view(
    run_id: str, events: Iterable[Event], standing: dict[str, dict[str, Any]] | None
) -> list[dict[str, Any]]:
    rows = []
    for e in events:
        if e.kind != "attempt_recorded":
            continue
        final, held = _known(e.payload)
        ledger_id = f"{run_id}/{e.payload['attempt_id']}"
        now = (standing or {}).get(ledger_id)
        rows.append(
            {
                "ledger_id": ledger_id,
                "decision_id": e.payload["decision_id"],
                "event_id": e.event_id,
                "then": {"status": e.payload["billing_status"], "final_ae": final, "held_ae": held},
                "now": now
                or {"status": UNKNOWN, "final_ae": None, "held_ae": None, "updated_at": None, "basis": None},
            }
        )
    return rows


def current(standing: dict[str, dict[str, Any]] | None) -> dict[str, Any]:
    if standing is None:
        return {"status": UNKNOWN, "final_ae": None, "held_ae": None, "updated_at": None}
    return {
        "status": "terkini",
        "final_ae": sum(a["final_ae"] for a in standing.values()),
        "held_ae": sum(a["held_ae"] for a in standing.values()),
        "updated_at": max((a["updated_at"] for a in standing.values()), default=None),
    }


def read_standing(path: Path, run_id: str, clock: Clock | None = None) -> dict[str, dict[str, Any]] | None:
    try:
        ledger = Ledger.read_only(path, clock)
    except LedgerError:
        return None
    try:
        return ledger.standing(run_id)
    finally:
        ledger.close()
