from __future__ import annotations

from ..models import FixtureResponse, Observation, ProviderResult


class FixtureProvider:
    source = "fixture"

    def __init__(self, responses: list[FixtureResponse]):
        self._responses = {(r.agent_id, r.day): r for r in responses}

    def handles(self, decision_id: str, obs: Observation) -> bool:
        return (obs.agent_id, obs.day) in self._responses

    def decide(self, decision_id: str, obs: Observation) -> ProviderResult:
        response = self._responses[obs.agent_id, obs.day]
        return ProviderResult(source=self.source, outcome=response.outcome, decision=response.decision)
