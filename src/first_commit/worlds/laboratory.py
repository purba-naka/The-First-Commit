from __future__ import annotations

from typing import TYPE_CHECKING

from ..aether import fixture_ledger
from ..agents import POLICIES
from ..cortex import Cortex
from ..gateway import Gateway
from ..models import Event, QueueItem, RunManifest, WorldState
from ..phases import PhaseContext, process
from ..pricing import scaled
from ..providers import Provider, Transport
from ..providers.fixture import (
    FIXTURE_PRICE,
    PREMIUM_FIXTURE_PRICE,
    CivicTransport,
    FixtureTransport,
    LanguageTransport,
    PolicyTransport,
    PortraitTransport,
)
from ..reducer import initial_state, reduce
from ..shocks import SUN, silence

if TYPE_CHECKING:
    from ..chronos import Engine


class LaboratoryRules:
    last_phase = "report"

    def initial_state(self, manifest: RunManifest) -> WorldState:
        return initial_state(manifest)

    def reduce(self, state: WorldState, events: list[Event]) -> WorldState:
        return reduce(state, events)

    def connect(self, engine: Engine, provider: Provider | None, minds: dict[str, Provider | None]) -> Cortex:
        config, manifest = engine.manifest.config, engine.manifest
        advisors = dict.fromkeys(config.consultants, provider)
        if provider is None:
            if config.mode != "fixture":
                raise ValueError("run live hanya dapat dilanjutkan lewat gateway live")
            engine.ledger = fixture_ledger(engine.ledger_path, manifest, engine.clock)

            def gateway(transport: Transport, **options: str) -> Gateway:
                if config.token_price_percent != 100:
                    transport.price = scaled(transport.price, config.token_price_percent)
                return Gateway(transport, engine.ledger, manifest, **options)

            name = config.fixture_policy
            provider = gateway(PolicyTransport(POLICIES[name]) if name else FixtureTransport(manifest.fixtures))
            if config.portraits:
                minds["portraits"] = gateway(PortraitTransport(config.seed), label="jati")
            if config.senate:
                minds["civics"] = gateway(CivicTransport(), label="suara")
            if config.speech:
                minds["voices"] = gateway(LanguageTransport(config.seed, config.speech.cost), label="kata")
            for consultant, spec in config.consultants.items():
                price = PREMIUM_FIXTURE_PRICE if spec.premium else FIXTURE_PRICE
                advisors[consultant] = gateway(PolicyTransport(POLICIES[spec.policy], price), owner=consultant)
        policy = config.policy
        cortex = Cortex(policy, POLICIES[policy], provider, engine.store, config.strategy)
        for consultant, source in advisors.items():
            cortex.advisors[consultant] = Cortex(policy, POLICIES[policy], source, engine.store)
        for name, source in minds.items():
            if source:
                setattr(cortex, name, Cortex(policy, POLICIES[policy], source, engine.store))
        return cortex

    def catch_up(self, engine: Engine) -> None:
        if engine.manifest.config.tracks_energy and engine.ledger:
            self.mirror(engine, engine.store.events())

    def mirror(self, engine: Engine, events: list[Event]) -> None:
        ledger, world = engine.ledger, engine.manifest.world_id
        for event in events:
            p = event.payload
            if event.kind == "agent_born":
                ledger.adopt(world, f"{world}/{p['agent_id']}")
                moves = [(gift["giver"], p["agent_id"], gift["energy_ae"]) for gift in p["gifts"]]
            elif event.kind == "agent_archived":
                moves = [(p["agent_id"], share["receiver"], share["energy_ae"]) for share in p["shares"]]
            elif event.kind == "group_founded":
                ledger.adopt(world, f"{world}/{p['group_id']}")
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
                    ledger.transfer(f"{world}/{giver}", f"{world}/{receiver}", amount, reason, True)

    def process(self, engine: Engine, item: QueueItem) -> PhaseContext:
        config = engine.manifest.config
        mirror = (lambda events: self.mirror(engine, events)) if engine.ledger and config.tracks_energy else None
        engine.cortex.close_gates(silence(engine.state))
        return process(engine.state, engine.manifest.scenario, engine.cortex, config, mirror)
