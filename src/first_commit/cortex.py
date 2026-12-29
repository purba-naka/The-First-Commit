from __future__ import annotations

from typing import Any

from .agents import InvalidAction, Policy, fallback, parse_action
from .models import (
    CLOSING_OUTCOMES,
    Attempt,
    KeepPlan,
    Observation,
    Outcome,
    Plan,
    ProviderResult,
    SetPlan,
    Strategy,
)
from .providers import Provider
from .store import RunStore


def decision_id_for(obs: Observation) -> str:
    return f"{obs.agent_id}-k{obs.day:04d}"


class Mind:
    def __init__(self, provider: Provider, journal: RunStore, measures_text: bool = False):
        self.provider = provider
        self.journal = journal
        self.measures_text = measures_text
        self.gate: str | None = None
        self._charged: dict[str, tuple[str, str, int]] = {}
        self._read_to = 0

    def savings(self, day: int) -> dict[str, Any] | None:
        if recorded := getattr(self.provider, "recorded_savings", None):
            return recorded(day)
        return self.provider.savings()

    def new_cycle(self, day: int, known: str | None, shares: dict[str, int]) -> dict[str, Any] | None:
        if recorded := getattr(self.provider, "new_cycle", None):
            return recorded(day)
        cycle_id = self.provider.cycle()
        if cycle_id is None or cycle_id == known:
            return None
        energy = dict(shares)
        for attempt_id, charge in self.provider.charges().items():
            agent_id = attempt_id.partition("-")[0]
            energy[agent_id] = max(0, energy[agent_id] - charge)
        return {"cycle_id": cycle_id, "energy": energy}

    def late_bills(self, day: int) -> list[dict[str, Any]]:
        if recorded := getattr(self.provider, "late_bills", None):
            return recorded(day)
        for event in self.journal.events(after=self._read_to):
            p, self._read_to = event.payload, event.seq
            if event.kind == "attempt_recorded":
                known = p["reserved_ae"] if p["cost_ae"] is None else p["cost_ae"]
                self._charged[p["attempt_id"]] = p["owner_id"], p["decision_id"], known
            elif event.kind == "energy_corrected":
                self._charged[p["attempt_id"]] = p["agent_id"], p["decision_id"], p["after_ae"]
        bills = []
        for attempt_id, charge in self.provider.charges().items() if self._read_to else ():
            decision_id = attempt_id.rpartition("-")[0]
            unheard = decision_id.partition("-")[0], decision_id, 0
            agent_id, decision_id, known = self._charged.get(attempt_id, unheard)
            if charge != known:
                bills.append(
                    {
                        "agent_id": agent_id,
                        "decision_id": decision_id,
                        "attempt_id": attempt_id,
                        "before_ae": known,
                        "after_ae": charge,
                    }
                )
        return bills

    def ask(self, decision_id: str, obs: Any) -> ProviderResult | None:
        entry = self.journal.journal_entry(decision_id)
        if entry is not None:
            result = entry[1]
            if result is None:
                result = self.provider.lost(decision_id)
                self.journal.journal_resolve(decision_id, result)
            return result
        if not self.provider.handles(decision_id, obs):
            return None
        if self.gate:
            return ProviderResult(source=self.provider.source, outcome="budget_denied", reason=self.gate)
        self.journal.journal_open(decision_id, self.provider.source)
        result = self.provider.decide(decision_id, obs)
        if result.outcome != "ok":
            result = result.model_copy(update={"decision": None})
        self.journal.journal_resolve(decision_id, result)
        return result


class Cortex(Mind):
    def __init__(
        self,
        policy_name: str,
        policy: Policy,
        provider: Provider,
        journal: RunStore,
        strategy: Strategy | None = None,
    ):
        super().__init__(provider, journal)
        self.policy_name = policy_name
        self.policy = policy
        self.strategy = strategy
        self.advisors: dict[str, Cortex] = {}
        self.portraits: Cortex | None = None
        self.civics: Cortex | None = None
        self.voices: Cortex | None = None

    def close_gates(self, reason: str | None) -> None:
        for mind in (self, *self.advisors.values(), self.portraits, self.civics, self.voices):
            if mind is not None:
                mind.gate = reason

    def resolve(self, obs: Observation, closed: dict[str, Outcome]) -> tuple[dict[str, Any], Attempt | None]:
        decision_id = decision_id_for(obs)
        action: SetPlan | KeepPlan | None = None
        source, outcome, reason, attempt, model_version, context = "rule", "ok", None, None, None, None
        if decision_id in closed:
            outcome = closed[decision_id]
        elif (result := self.ask(decision_id, obs)) is None:
            action = self.policy(obs)
        else:
            source, outcome, reason, attempt = result.source, result.outcome, result.reason, result.attempt
            model_version, context = result.model_version, result.context
            if outcome == "ok":
                try:
                    action = parse_action(result.decision, obs)
                except InvalidAction as error:
                    outcome, reason = "invalid", str(error)

        if isinstance(action, SetPlan):
            applied, plan = "set_plan", self._plan(decision_id, obs, action, source)
        elif isinstance(action, KeepPlan):
            applied, plan = "keep_plan", obs.plan
        else:
            applied, plan = self._without_advice(decision_id, obs)
        payload = {
            "decision_id": decision_id,
            "observation_id": obs.observation_id,
            "actor_id": obs.agent_id,
            "source": source,
            "rule_id": self.policy_name if source == "rule" else None,
            "model_version": model_version,
            "triggers": list(obs.triggers),
            "outcome": outcome,
            "reason": reason,
            "applied_action": applied,
            "closed": outcome in CLOSING_OUTCOMES,
            "cost_ae": attempt.cost_ae or 0 if attempt else 0,
            "plan": plan.model_dump(mode="json"),
        }
        if obs.memories and source != "rule":
            payload["memory_ids"] = [m.memory_id for m in obs.memories]
        if context:
            payload["context"] = context.recorded()
        return payload, attempt

    def apply_rule(self, obs: Observation, action: SetPlan, rule_id: str) -> dict[str, Any]:
        decision_id = decision_id_for(obs)
        return {
            "decision_id": decision_id,
            "observation_id": obs.observation_id,
            "actor_id": obs.agent_id,
            "source": "rule",
            "rule_id": rule_id,
            "model_version": None,
            "triggers": list(obs.triggers),
            "outcome": "ok",
            "reason": None,
            "applied_action": "set_plan",
            "closed": False,
            "cost_ae": 0,
            "plan": self._plan(decision_id, obs, action, "rule").model_dump(mode="json"),
        }

    def _without_advice(self, decision_id: str, obs: Observation) -> tuple[str, Plan]:
        if obs.plan and obs.plan.active(obs.day):
            return "continue_plan", obs.plan
        return "fallback", self._plan(decision_id, obs, fallback(obs), "fallback")

    def reject(self, obs: Observation, payload: dict[str, Any], reason: str) -> dict[str, Any]:
        applied, plan = self._without_advice(payload["decision_id"], obs)
        return {
            **payload,
            "outcome": "invalid",
            "reason": reason,
            "applied_action": applied,
            "plan": plan.model_dump(mode="json"),
        }

    @staticmethod
    def _plan(decision_id: str, obs: Observation, action: SetPlan, origin: str) -> Plan:
        return Plan(
            plan_id=f"{obs.agent_id}-p{obs.day:04d}",
            decision_id=decision_id,
            start_day=obs.day,
            valid_days=action.valid_days,
            sell=action.sell,
            buy=action.buy,
            review_on=action.review_on,
            origin=origin,
        )
