from __future__ import annotations

from typing import Protocol

from ..models import Observation, ProviderResult, Source


class Provider(Protocol):
    @property
    def source(self) -> Source: ...

    def handles(self, decision_id: str, obs: Observation) -> bool: ...

    def decide(self, decision_id: str, obs: Observation) -> ProviderResult: ...
