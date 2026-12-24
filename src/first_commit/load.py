from __future__ import annotations

import tempfile
import time
from pathlib import Path
from typing import Any

from .chronos import Engine
from .clock import Clock
from .models import Household, RunConfig, Scenario
from .runs import DB_NAME, create_run
from .scenario import load_scenario


def crowd(base: Scenario, size: int) -> Scenario:
    households = [
        Household(agent_id=f"h{i:04d}", name=f"Warga {i}", produces="food" if i % 2 else "water")
        for i in range(1, size + 1)
    ]
    return base.model_copy(update={"scenario_id": f"{base.scenario_id}_{size}", "households": households})


def load_test(sizes: list[int], days: int, clock: Clock, energy_ae: int, grow_energy: bool = False) -> list[dict[str, Any]]:
    base, rows = load_scenario("pasar_fajar_ketat"), []
    for size in sizes:
        energy = energy_ae * size // 10 if grow_energy else energy_ae
        config = RunConfig(days=days, strategy="planned", fixture_policy="planner", energy_ae=energy)
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            path, engine = create_run(Path(folder), crowd(base, size), config, [], clock, run_id=f"beban-{size}")
            started = time.perf_counter()
            engine.run_until()
            spent = time.perf_counter() - started
            engine.close()
            rows.append(_row(engine, size, days, energy, spent, (path / DB_NAME).stat().st_size))
    return rows


def _row(engine: Engine, size: int, days: int, energy: int, spent: float, stored: int) -> dict[str, Any]:
    folk = engine.state.agents.values()
    return {
        "agents": size,
        "energy_ae": energy,
        "seconds_per_day": round(spent / days, 3),
        "events_per_day": engine.state.log_seq // days,
        "megabytes_per_day": round(stored / days / 1_000_000, 2),
        "thinkers_percent": round(100 * sum(a.paid_decisions > 0 for a in folk) / size, 1),
        "service_percent": round(100 * engine.state.score / (size * days), 1),
    }
