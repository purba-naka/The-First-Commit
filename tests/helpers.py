from datetime import UTC, datetime, timedelta

from first_commit.chronos import Engine
from first_commit.models import RunConfig
from first_commit.scenario import build_manifest, load_scenario
from first_commit.store import RunStore


class FakeClock:
    def __init__(self):
        self.elapsed = 0.0
        self.on_sleep = None

    def utcnow(self):
        return datetime(2026, 1, 1, tzinfo=UTC) + timedelta(seconds=self.elapsed)

    def monotonic(self):
        return self.elapsed

    def sleep(self, seconds):
        self.elapsed += seconds
        if self.on_sleep:
            self.on_sleep(self)


def make_engine(path=":memory:", scenario="pasar_fajar", clock=None, fixtures=None, **config):
    clock = clock or FakeClock()
    scenario = load_scenario(scenario) if isinstance(scenario, str) else scenario
    manifest = build_manifest(scenario, RunConfig(**config), clock.utcnow().isoformat(), fixtures=fixtures)
    return Engine.create(RunStore(path, clock), manifest, clock)


def reopen(path, clock=None):
    clock = clock or FakeClock()
    return Engine(RunStore(path, clock), clock)
