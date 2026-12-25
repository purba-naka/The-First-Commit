from __future__ import annotations

from typing import Any

from .akasha import recall_candidates
from .shadow import state_at_decision
from .store import RunStore


def exposure(store: RunStore, decision_id: str) -> dict[str, Any]:
    made = next(
        (e for e in store.events() if e.kind == "decision_made" and e.payload["decision_id"] == decision_id), None
    )
    if made is None:
        raise LookupError(f"keputusan {decision_id} tidak ada di rekaman")
    state, context = state_at_decision(store, made.day), made.payload.get("context")
    obs = state.observations[made.payload["actor_id"]]
    loaded = context["memories_loaded"] if context else None
    return {
        "decision_id": decision_id,
        "observation_id": obs.observation_id,
        "prompt_version": context["prompt_version"] if context else None,
        "delivery": context["delivery"] if context else "tidak diketahui",
        "processed": context.get("processed") if context else None,
        "found": [m.memory_id for m in recall_candidates(state, obs)] if store.manifest().config.memory else [],
        "selected": [m.memory_id for m in obs.memories],
        "loaded": loaded,
        "sent": loaded if context and context["delivery"] == "terkirim" else [] if context else None,
        "identity_loaded": context["identity_loaded"] if context else None,
    }
