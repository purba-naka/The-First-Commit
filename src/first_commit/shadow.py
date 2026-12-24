from __future__ import annotations

from pathlib import Path

from .agents import category_of
from .chronos import Engine
from .clock import Clock
from .models import CLOSING_OUTCOMES, Category, Observation, ProviderResult, Source, Strict, WorldState
from .reducer import reduce
from .rng import SplitMix64
from .runs import DB_NAME, open_store
from .store import RunStore

HORIZON_DAYS = 7


class Sample(Strict):
    run: str
    day: int
    agent_id: str
    category: Category

    @property
    def sample_id(self) -> str:
        return f"{self.run}/{self.agent_id}-d{self.day:04d}"


class Score(Strict):
    days_met: int
    worst_stock: int
    city_days_met: int


class NoResult:
    source: Source = "fixture"

    def __init__(self, decision_id: str | None = None, result: ProviderResult | None = None):
        self._decision_id = decision_id
        self._result = result

    def handles(self, decision_id: str, obs: Observation) -> bool:
        return self._result is not None and decision_id == self._decision_id

    def decide(self, decision_id: str, obs: Observation) -> ProviderResult:
        return self._result

    def lost(self, decision_id: str) -> ProviderResult:
        raise LookupError(decision_id)


def collect_samples(runs: Path, category: Category, clock: Clock, seed: int = 42) -> list[Sample]:
    found: dict[tuple[str, str], list[Sample]] = {}
    for path in sorted(p.parent for p in runs.glob(f"*/{DB_NAME}")):
        store = open_store(path, clock)
        try:
            last_day = store.manifest().config.days - HORIZON_DAYS + 1
            for e in store.events():
                if e.kind != "decision_made" or e.day > last_day or e.payload["outcome"] in CLOSING_OUTCOMES:
                    continue
                if category_of(e.payload["triggers"]) == category:
                    agent_id = e.payload["actor_id"]
                    sample = Sample(run=path.name, day=e.day, agent_id=agent_id, category=category)
                    found.setdefault((path.name, agent_id), []).append(sample)
        finally:
            store.close()
    rng = SplitMix64.from_seed(seed, f"samples:{category}")
    picked = [options[rng.next() % len(options)] for _, options in sorted(found.items())]
    return rng.shuffled(picked)


def state_at_decision(store: RunStore, day: int) -> WorldState:
    start = store.checkpoint(day - 1)
    morning = []
    for event in store.events(after=start.log_seq):
        if event.day != day or event.phase not in ("supply", "production", "observation"):
            break
        morning.append(event)
    return reduce(start, morning)


def rollout(store: RunStore, sample: Sample, decision_id: str, result: ProviderResult | None) -> Score:
    state = state_at_decision(store, sample.day)
    manifest = store.manifest()
    neutral = manifest.config.model_copy(
        update={
            "mode": "fixture",
            "strategy": None,
            "fixture_policy": None,
            "policy": "baseline",
            "api_agents": [],
            "hiring": None,
            "consultants": {},
            "memory": False,
            "storytelling": False,
            "skills": [],
            "genesis": None,
            "portraits": False,
            "senate": None,
            "speech": None,
            "sun": None,
            "interventions": [],
        }
    )
    scratch = RunStore(":memory:")
    try:
        scratch.initialize(manifest.model_copy(update={"config": neutral}), state)
        engine = Engine(scratch, state=state, provider=NoResult(decision_id, result))
        engine.run_until(sample.day + HORIZON_DAYS - 1)
        days = range(sample.day, sample.day + HORIZON_DAYS)
        stocks = [min(scratch.checkpoint(day).agents[sample.agent_id].stock.values()) for day in days]
        fed = [e.payload["agent_id"] for e in scratch.events() if e.kind == "consumed" and e.payload["met"]]
        return Score(days_met=fed.count(sample.agent_id), worst_stock=min(stocks), city_days_met=len(fed))
    finally:
        scratch.close()
