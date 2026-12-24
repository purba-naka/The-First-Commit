from __future__ import annotations

from typing import Literal

from .aether import fixture_ledger
from .agents import POLICIES
from .clock import Clock, SystemClock
from .cortex import Cortex
from .gateway import Gateway
from .models import Event, QueueItem, RunManifest, WorldState
from .netguard import offline
from .phases import process
from .pricing import scaled
from .providers import Provider, Transport
from .providers.fixture import (
    FIXTURE_PRICE,
    PREMIUM_FIXTURE_PRICE,
    CivicTransport,
    FixtureTransport,
    LanguageTransport,
    PolicyTransport,
    PortraitTransport,
)
from .reducer import initial_state, reduce
from .shocks import SUN, silence
from .store import RunStore

LEDGER_NAME = "billing-fixture.sqlite"
RunStatus = Literal["paused", "reached", "finished"]


class Engine:
    def __init__(
        self,
        store: RunStore,
        clock: Clock | None = None,
        state: WorldState | None = None,
        provider: Provider | None = None,
        portraits: Provider | None = None,
        civics: Provider | None = None,
        voices: Provider | None = None,
    ):
        self.store = store
        self.clock = clock or SystemClock()
        self.manifest = store.manifest()
        self.ledger = getattr(provider, "ledger", None)
        config = self.manifest.config
        advisors = dict.fromkeys(config.consultants, provider)
        if provider is None:
            if self.manifest.config.mode != "fixture":
                raise ValueError("run live hanya dapat dilanjutkan lewat gateway live")
            path = store.path.with_name(LEDGER_NAME) if store.path else ":memory:"
            self.ledger = fixture_ledger(path, self.manifest, self.clock)
            name = self.manifest.config.fixture_policy
            transport = PolicyTransport(POLICIES[name]) if name else FixtureTransport(self.manifest.fixtures)
            provider = self._fixture_gateway(transport)
            if config.portraits:
                portraits = self._fixture_gateway(PortraitTransport(config.seed), label="jati")
            if config.senate:
                civics = self._fixture_gateway(CivicTransport(), label="suara")
            if config.speech:
                voices = self._fixture_gateway(LanguageTransport(config.seed, config.speech.cost), label="kata")
            for consultant, spec in config.consultants.items():
                price = PREMIUM_FIXTURE_PRICE if spec.premium else FIXTURE_PRICE
                advice = PolicyTransport(POLICIES[spec.policy], price)
                advisors[consultant] = self._fixture_gateway(advice, owner=consultant)
        policy = self.manifest.config.policy
        self.cortex = Cortex(policy, POLICIES[policy], provider, store, self.manifest.config.strategy)
        for consultant, source in advisors.items():
            self.cortex.advisors[consultant] = Cortex(policy, POLICIES[policy], source, store)
        if portraits:
            self.cortex.portraits = Cortex(policy, POLICIES[policy], portraits, store)
        if civics:
            self.cortex.civics = Cortex(policy, POLICIES[policy], civics, store)
        if voices:
            self.cortex.voices = Cortex(policy, POLICIES[policy], voices, store)
        self.state = state or self._recover()
        self._sync_energy(store.events() if config.tracks_energy and self.ledger else [])

    @classmethod
    def create(
        cls,
        store: RunStore,
        manifest: RunManifest,
        clock: Clock | None = None,
        provider: Provider | None = None,
        portraits: Provider | None = None,
    ) -> Engine:
        store.initialize(manifest, initial_state(manifest))
        return cls(store, clock, provider=provider, portraits=portraits)

    def _fixture_gateway(self, transport: Transport, **options: str) -> Gateway:
        percent = self.manifest.config.token_price_percent
        if percent != 100:
            transport.price = scaled(transport.price, percent)
        return Gateway(transport, self.ledger, self.manifest, **options)

    def _sync_energy(self, events: list[Event]) -> None:
        if self.ledger is None:
            return
        world = self.manifest.world_id
        for event in events:
            p = event.payload
            if event.kind == "agent_born":
                self.ledger.adopt(world, f"{world}/{p['agent_id']}")
                moves = [(gift["giver"], p["agent_id"], gift["energy_ae"]) for gift in p["gifts"]]
            elif event.kind == "agent_archived":
                moves = [(p["agent_id"], share["receiver"], share["energy_ae"]) for share in p["shares"]]
            elif event.kind == "group_founded":
                self.ledger.adopt(world, f"{world}/{p['group_id']}")
                continue
            elif event.kind == "dues_paid":
                moves = [(member, p["group_id"], amount) for member, amount in p["payments"].items()]
            elif event.kind == "energy_released":
                moves = [(SUN, member, amount) for member, amount in p["payments"].items()]
            elif event.kind == "law_enacted":
                moves = [(p["group_id"], member, amount) for member, amount in p["payments"].items()]
            else:
                continue
            for giver, receiver, amount in moves:
                if amount:
                    reason = f"{world}:{event.event_id}:{giver}:{receiver}"
                    self.ledger.transfer(f"{world}/{giver}", f"{world}/{receiver}", amount, reason, True)

    def close(self) -> None:
        self.store.close()
        if self.ledger:
            self.ledger.close()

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
        config = self.manifest.config
        mirror = self._sync_energy if self.ledger and config.tracks_energy else None
        self.cortex.close_gates(silence(self.state))
        with offline():
            ctx = process(self.state, self.manifest.scenario, self.cortex, config, mirror)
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
