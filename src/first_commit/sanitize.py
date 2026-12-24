from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable
from typing import Any

from .models import CLOSING_OUTCOMES, Event, RunManifest, WorldState

PRIVATE_TEXT = "[privat]"
PRIVATE_MEMORIES = frozenset({"pengalaman", "wasiat"})
SECRET = re.compile(r"sk-[A-Za-z0-9_-]{8,}|bearer\s+\S{8,}|authorization|api[_-]?key", re.IGNORECASE)


class SecretFound(ValueError):
    pass


def refuse_secrets(name: str, text: str) -> str:
    if SECRET.search(text):
        raise SecretFound(f"{name} memuat pola rahasia, arsip dibatalkan")
    return text


def _mask(text: str | None) -> str | None:
    if text is None or text.startswith("privat:"):
        return text
    return f"privat:{hashlib.sha256(text.encode()).hexdigest()[:12]}"


def _keep(p: dict[str, Any], live: bool) -> dict[str, Any]:
    return p


def _answer(p: dict[str, Any], live: bool) -> dict[str, Any]:
    p = {**p, "reason": None} if p["outcome"] in CLOSING_OUTCOMES else p
    if "context" in p:
        p = {**p, "context": {k: v for k, v in p["context"].items() if k != "body_sha256"}}
    return {**p, "cost_ae": 0} if live else p


def _unheard(p: dict[str, Any], live: bool) -> dict[str, Any]:
    return {**_answer(p, live), "text": PRIVATE_TEXT if p["text"] else None}


def _letter(p: dict[str, Any], live: bool) -> dict[str, Any]:
    return {**p, "letter": {**p["letter"], "text": PRIVATE_TEXT}}


def _attempt(p: dict[str, Any], live: bool) -> dict[str, Any]:
    p = {k: v for k, v in p.items() if k != "attempt_id"}
    return {**p, "billing_status": "private", "reserved_ae": 0, "cost_ae": 0} if live else p


def _portrait(p: dict[str, Any], live: bool) -> dict[str, Any]:
    return {**_answer(p, live), "text": _mask(p["text"])}


def _observation(p: dict[str, Any], live: bool) -> dict[str, Any]:
    p = dict(p)
    if "memories" in p:
        p["memories"] = [{**m, "text": PRIVATE_TEXT} for m in p["memories"]]
    if "portrait" in p:
        p["portrait"] = _mask(p["portrait"])
    return p


def _memory(p: dict[str, Any], live: bool) -> dict[str, Any]:
    return {**p, "text": PRIVATE_TEXT} if p["kind"] in PRIVATE_MEMORIES else p


def _birth(p: dict[str, Any], live: bool) -> dict[str, Any]:
    if p["portrait"]:
        p = {**p, "portrait": {**p["portrait"], "text": _mask(p["portrait"]["text"])}}
    return {**p, "gifts": [{**g, "energy_ae": 0} for g in p["gifts"]]} if live else p


def _farewell(p: dict[str, Any], live: bool) -> dict[str, Any]:
    p = {**p, "message": PRIVATE_TEXT}
    return {**p, "shares": [{**s, "energy_ae": 0} for s in p["shares"]]} if live else p


SANITIZERS: dict[str, Callable[[dict[str, Any], bool], dict[str, Any]]] = {
    "decision_made": _answer,
    "civic_answer": _answer,
    "words_spoken": _unheard,
    "words_heard": _answer,
    "letter_sent": _unheard,
    "letter_received": _letter,
    "letter_read": _answer,
    "attempt_recorded": _attempt,
    "portrait_written": _portrait,
    "observation_frozen": _observation,
    "memory_written": _memory,
    "agent_born": _birth,
    "agent_archived": _farewell,
    **dict.fromkeys(
        (
            "day_opened",
            "supply_changed",
            "produced",
            "plan_reused",
            "trade_executed",
            "order_settled",
            "prices_published",
            "skill_licensed",
            "skill_disabled",
            "assembly_failed",
            "proposal_rejected",
            "vote_rejected",
            "group_founded",
            "member_joined",
            "member_left",
            "dues_paid",
            "proposal_opened",
            "vote_cast",
            "vote_closed",
            "proposal_returned",
            "law_enacted",
            "letter_refused",
            "intervention_started",
            "intervention_ended",
            "memories_lost",
            "energy_released",
            "agent_slept",
            "agent_woke",
            "status_changed",
            "tender_opened",
            "bid_placed",
            "contract_accepted",
            "contract_delivered",
            "contract_settled",
            "consumed",
            "stock_discarded",
            "item_done",
            "day_closed",
        ),
        _keep,
    ),
}


def sanitize_event(event: Event, live: bool) -> Event:
    clean = SANITIZERS.get(event.kind)
    if clean is None:
        raise ValueError(f"{event.event_id}: jenis event {event.kind} belum punya aturan sanitasi")
    return event.model_copy(update={"payload": clean(event.payload, live)})


def sanitize_state(state: WorldState, live: bool) -> WorldState:
    clean = state.model_copy(deep=True)
    for agent in [*clean.agents.values(), *clean.archive.values()]:
        if agent.portrait:
            agent.portrait.text = _mask(agent.portrait.text)
        if live:
            agent.energy_ae = 0
    for memories in clean.memories.values():
        for memory in memories:
            if memory.kind in PRIVATE_MEMORIES:
                memory.text = PRIVATE_TEXT
    return clean


def sanitize_manifest(manifest: RunManifest) -> RunManifest:
    fixtures = [f if f.outcome == "ok" else f.model_copy(update={"decision": None}) for f in manifest.fixtures]
    return manifest.model_copy(update={"fixtures": fixtures})


def state_text(state: WorldState) -> str:
    return json.dumps(state.recorded(), ensure_ascii=False, indent=1) + "\n"


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def state_digest(state: WorldState, live: bool) -> str:
    return digest(state_text(sanitize_state(state, live)))
