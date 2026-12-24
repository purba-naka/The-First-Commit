from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any, Literal

from .models import SCHEMA_VERSION, RunManifest, WorldState
from .reducer import check_sequence, reduce
from .store import RunStore

DocumentKind = Literal["manifest", "state"]


class SchemaMismatch(ValueError):
    pass


def _add_fork_origin(kind: DocumentKind, document: dict[str, Any]) -> dict[str, Any]:
    return {**document, "fork": None} if kind == "manifest" else document


MIGRATIONS: dict[int, Callable[[DocumentKind, dict[str, Any]], dict[str, Any]]] = {1: _add_fork_origin}


def migrate(kind: DocumentKind, document: dict[str, Any]) -> dict[str, Any]:
    version = document.get("schema_version")
    if not isinstance(version, int) or version > SCHEMA_VERSION:
        raise SchemaMismatch(f"{kind} memakai skema {version}, program ini mengenal sampai {SCHEMA_VERSION}")
    while version < SCHEMA_VERSION:
        step = MIGRATIONS.get(version)
        if step is None:
            raise SchemaMismatch(f"tidak ada migrasi {kind} dari skema {version}")
        version += 1
        document = {**step(kind, document), "schema_version": version}
    return document


def current_manifest(manifest: RunManifest) -> RunManifest:
    return RunManifest.model_validate_json(json.dumps(migrate("manifest", manifest.model_dump(mode="json"))))


def current_state(state: WorldState) -> WorldState:
    return WorldState.model_validate_json(json.dumps(migrate("state", state.model_dump(mode="json"))))


def _covers(old: Any, new: Any) -> bool:
    if isinstance(old, dict):
        return isinstance(new, dict) and all(key in new and _covers(value, new[key]) for key, value in old.items())
    if isinstance(old, list):
        return isinstance(new, list) and len(old) == len(new) and all(map(_covers, old, new))
    return old == new


def rebuild_state(store: RunStore, day: int | None = None) -> WorldState:
    stored, opening = store.checkpoint(day), store.opening()
    events = [e for e in store.events(after=opening.log_seq) if e.seq <= stored.log_seq]
    check_sequence(events, opening.log_seq, stored.log_seq)
    state = reduce(opening, events)
    if stored.schema_version == SCHEMA_VERSION:
        same = state == stored
    else:
        same = _covers(stored.model_dump(mode="json", exclude_unset=True), state.model_dump(mode="json"))
    if not same:
        raise SchemaMismatch(f"event log tidak menghasilkan checkpoint hari {stored.day}")
    return current_state(state)
