from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal

from .clock import Clock, SystemClock
from .models import QueueItem
from .netguard import offline
from .providers import Provider
from .store import RunStore
from .worlds import rules_for

LEDGER_NAME = "billing-fixture.sqlite"
RunStatus = Literal["paused", "reached", "finished"]


class Engine:
    def __init__(
        self,
        store: RunStore,
        clock: Clock | None = None,
        state: Any = None,
        provider: Provider | None = None,
        portraits: Provider | None = None,
        civics: Provider | None = None,
        voices: Provider | None = None,
        observer: Callable[[RunStore], None] | None = None,
    ):
        self.store = store
        self.clock = clock or SystemClock()
        self.manifest = store.manifest()
        self.rules = rules_for(self.manifest)
        self.ledger = getattr(provider, "ledger", None)
        self.observer = observer
        self.observer_error: str | None = None
        minds = {"portraits": portraits, "civics": civics, "voices": voices}
        self.cortex = self.rules.connect(self, provider, minds)
        self.state = state or self._recover()
        self.rules.catch_up(self)

    @classmethod
    def create(
        cls,
        store: RunStore,
        manifest: Any,
        clock: Clock | None = None,
        provider: Provider | None = None,
        portraits: Provider | None = None,
        observer: Callable[[RunStore], None] | None = None,
    ) -> Engine:
        store.initialize(manifest, rules_for(manifest).initial_state(manifest))
        return cls(store, clock, provider=provider, portraits=portraits, observer=observer)

    @property
    def ledger_path(self) -> Path | str:
        return self.store.path.with_name(LEDGER_NAME) if self.store.path else ":memory:"

    def close(self) -> None:
        self.store.close()
        if self.ledger:
            self.ledger.close()

    def _recover(self) -> Any:
        checkpoint = self.store.checkpoint()
        return self.rules.reduce(checkpoint, self.store.events(after=checkpoint.log_seq))

    @property
    def finished(self) -> bool:
        return not self.state.queue

    def next_event(self) -> QueueItem | None:
        if self.finished:
            return None
        item = self.state.queue[0]
        with offline():
            ctx = self.rules.process(self, item)
        closes_day = item.phase_name == self.rules.last_phase
        self.store.append(ctx.events, checkpoint=ctx.state if closes_day else None)
        self.state = ctx.state
        if closes_day and self.observer:
            self._show()
        return item

    def _show(self) -> None:
        if self.store.path is None:
            return
        try:
            with RunStore.read_only(self.store.path) as view, offline():
                self.observer(view)
        except Exception as error:
            self.observer_error = f"hari {self.state.day}: {type(error).__name__}"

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
            if item.phase_name == self.rules.last_phase and self.state.queue and self.state.queue[0].day <= target:
                self._pace(started)
                started = self.clock.monotonic()
        return "finished" if self.finished else "reached"

    def _pace(self, started: float) -> None:
        deadline = started + self.manifest.config.seconds_per_day
        while (remaining := deadline - self.clock.monotonic()) > 0 and not self.store.paused:
            self.clock.sleep(min(1.0, remaining))
