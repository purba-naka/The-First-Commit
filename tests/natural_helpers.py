from first_commit.chronos import Engine
from first_commit.live import describe_provider
from first_commit.scenario import load_natural_fixture
from first_commit.store import RunStore
from first_commit.worlds.natural import build_natural_manifest
from first_commit.worlds.natural_types import NaturalAnswer, NaturalConfig, NaturalFixture
from helpers import FakeClock


def reply(day, agent_id, action=None, goals=(), note=None, **fields):
    if action is not None:
        fields["decision"] = {"action": action, "goal_changes": list(goals), "memory_note": note}
    return NaturalAnswer(day=day, agent_id=agent_id, **fields)


def scripted(*answers, generator="diam"):
    return NaturalFixture(fixture_id="uji", label="uji", generator=generator, answers=list(answers))


def natural_manifest(fixture=None, run_id="natural-uji", prompt=None, **config):
    fixture = fixture or load_natural_fixture("natural_observe_demo")
    created = FakeClock().utcnow().isoformat()
    provider = describe_provider(None) if prompt is None else describe_provider(None, prompt)
    return build_natural_manifest(NaturalConfig(**config), created, run_id, fixture, provider)


def make_natural(*answers, path=":memory:", generator="diam", clock=None, observer=None, demo=False, prompt=None, **config):
    clock = clock or FakeClock()
    manifest = natural_manifest(None if demo else scripted(*answers, generator=generator), prompt=prompt, **config)
    return Engine.create(RunStore(path, clock), manifest, clock, observer=observer)


def happened(engine, kind, day=None, agent_id=None):
    return [
        e.payload
        for e in engine.store.events()
        if e.kind == kind and day in (None, e.day) and agent_id in (None, e.payload.get("agent_id"))
    ]


def housemates(engine):
    homes = {}
    for being in engine.state.beings.values():
        homes.setdefault(being.place_id, []).append(being.agent_id)
    return homes
