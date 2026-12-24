from __future__ import annotations

from typing import Literal

from .agents import POLICIES
from .clock import Clock, SystemClock
from .cortex import Cortex
from .models import QueueItem, RunManifest, WorldState
from .netguard import offline
from .phases import process
from .providers import Provider
from .providers.fixture import FixtureProvider
from .reducer import initial_state, reduce
from .store import RunStore

RunStatus = Literal["paused", "reached", "finished"]


class Engine:
    def __init__(
        self,
        store: RunStore,
        clock: Clock | None = None,
        state: WorldState | None = None,
        provider: Provider | None = None,
    ):
        self.store = store
        self.clock = clock or SystemClock()
        self.manifest = store.manifest()
        if self.manifest.config.mode != "fixture":
            raise ValueError(f"mode {self.manifest.config.mode} belum tersedia sebelum PR 04")
        policy = self.manifest.config.policy
        self.cortex = Cortex(
            policy, POLICIES[policy], provider or FixtureProvider(self.manifest.fixtures), store
        )
        self.state = state or self._recover()

    @classmethod
    def create(cls, store: RunStore, manifest: RunManifest, clock: Clock | None = None) -> Engine:
        store.initialize(manifest, initial_state(manifest))
        return cls(store, clock)

    def _recover(self) -> WorldState:
        checkpoint = self.store.checkpoint()
        return reduce(checkpoint, self.store.events(after=checkpoint.log_seq))

    @property
    def finished(self) -> bool:
        return not self.state.queue

    def next_event(self) -> QueueItem | None:
        if self.finished:
            return None
        item = self.state.queue[0]
        with offline():
            ctx = process(self.state, self.manifest.scenario, self.cortex)
        closes_day = item.phase_name == "report"
        self.store.append(ctx.events, checkpoint=ctx.state if closes_day else None)
        self.state = ctx.state
        return item

    def step_day(self) -> int:
        if self.finished:
            return self.state.day
        day = self.state.queue[0].day
        while self.state.queue and self.state.queue[0].day == day:
            self.next_event()
        return day

    def run_until(self, day: int | None = None) -> RunStatus:
        target = self.state.horizon if day is None else min(day, self.state.horizon)
        started = self.clock.monotonic()
        while self.state.queue and self.state.queue[0].day <= target:
            if self.store.paused:
                return "paused"
            item = self.next_event()
            if item.phase_name == "report" and self.state.queue and self.state.queue[0].day <= target:
                self._pace(started)
                started = self.clock.monotonic()
        return "finished" if self.finished else "reached"

    def _pace(self, started: float) -> None:
        deadline = started + self.manifest.config.seconds_per_day
        while (remaining := deadline - self.clock.monotonic()) > 0 and not self.store.paused:
            self.clock.sleep(min(1.0, remaining))
