from __future__ import annotations

import json
from typing import Any

from ..models import RULES_VERSION, Observation, RunManifest, Strict, WorldState
from .natural_types import NATURAL_RULES, NaturalManifest, NaturalObservation, NaturalState

LABORATORY = "laboratory"
NATURAL = "natural"
SUPPORTED = {LABORATORY: frozenset({RULES_VERSION}), NATURAL: frozenset({NATURAL_RULES})}
_TYPES: dict[str, tuple[type[Strict], type[Strict], type[Strict]]] = {
    LABORATORY: (RunManifest, WorldState, Observation),
    NATURAL: (NaturalManifest, NaturalState, NaturalObservation),
}


class UnsupportedWorld(ValueError):
    pass


def _types(kind: Any) -> tuple[type[Strict], type[Strict], type[Strict]]:
    if kind not in _TYPES:
        raise UnsupportedWorld(f"world_kind {kind} tidak dikenal, pilihannya {', '.join(_TYPES)}")
    return _TYPES[kind]


def decode_manifest(text: str) -> RunManifest | NaturalManifest:
    kind = json.loads(text).get("world_kind", LABORATORY)
    return _types(kind)[0].model_validate_json(text)


def decode_state(manifest: RunManifest | NaturalManifest, text: str) -> WorldState | NaturalState:
    return _types(manifest.world_kind)[1].model_validate_json(text)


def decode_observation(manifest: RunManifest | NaturalManifest, text: str) -> Observation | NaturalObservation:
    return _types(manifest.world_kind)[2].model_validate_json(text)


def check_rules(manifest: RunManifest | NaturalManifest) -> None:
    if manifest.rules_version not in SUPPORTED[manifest.world_kind]:
        known = ", ".join(sorted(SUPPORTED[manifest.world_kind]))
        raise UnsupportedWorld(
            f"rekaman {manifest.world_kind} memakai aturan {manifest.rules_version}, engine memakai {known}"
        )


def require_laboratory(manifest: RunManifest | NaturalManifest, action: str) -> RunManifest:
    if manifest.world_kind != LABORATORY:
        raise UnsupportedWorld(f"{action} belum didukung untuk dunia {manifest.world_kind}, tidak ada yang diubah")
    return manifest


def rules_for(manifest: RunManifest | NaturalManifest) -> Any:
    check_rules(manifest)
    if manifest.world_kind == NATURAL:
        from .natural import NaturalRules

        return NaturalRules()
    from .laboratory import LaboratoryRules

    return LaboratoryRules()
