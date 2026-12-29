from __future__ import annotations

import json
import os
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from .aether import Ledger, LedgerError
from .chronos import LEDGER_NAME, Engine
from .clock import Clock
from .live import LiveAccess, LiveNotReady, reconcile
from .models import Event
from .observer import WINDOW_DAYS, daily_observer
from .providers import DeliveryTimeout, NotSent
from .runs import DB_NAME, create_natural_run, open_store, reopen
from .settings import Settings
from .worlds.natural_types import BEINGS, NaturalConfig, NaturalFixture

STATUS = "keeper.json"
FOREVER_DAYS = 1_000_000
LEAST_ROOM_AE = 2_500
CYCLE_MARGIN = timedelta(minutes=30)
KEEP_CHECKPOINT_DAYS = WINDOW_DAYS + 5
CHECKPOINT_EVERY = 30
RETRY_SECONDS = 300
LONGEST_NAP = 30
CYCLE_MINUTES = 30 * 24 * 60
LIFE_SHARE = Decimal("0.6")
ENERGY_MAX_AE = next(m.le for m in NaturalConfig.model_fields["energy_ae"].metadata if getattr(m, "le", None))


@dataclass(frozen=True)
class KeepProfile:
    minutes: Decimal
    days_per_cycle: int
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def keep_profile(settings: Settings, minutes: Decimal | float | None = None) -> KeepProfile:
    minutes = Decimal(str(settings.minutes_per_day if minutes is None else minutes))
    days = int(Decimal(CYCLE_MINUTES) / minutes)
    found = KeepProfile(minutes, days)
    population, world = len(BEINGS), settings.run_cap_usd
    if world * 1_000_000 > ENERGY_MAX_AE:
        found.errors.append(f"batas dunia ${world} melebihi batas satu dunia ${Decimal(ENERGY_MAX_AE) / 1_000_000}")
    if settings.run_cap_calls < population:
        found.errors.append(f"kuota panggilan {settings.run_cap_calls} kurang dari {population}, satu hari pun tidak cukup")
    elif settings.run_cap_calls < population * days:
        found.warnings.append(
            f"kuota panggilan cukup sampai sekitar hari simulasi {settings.run_cap_calls // population} "
            f"dari {days} per siklus, sesudahnya dunia menunggu siklus berikutnya"
        )
    if settings.cycle_cap_usd is not None and world > settings.cycle_cap_usd * LIFE_SHARE:
        found.warnings.append(
            f"batas dunia ${world} lebih dari 60% batas siklus ${settings.cycle_cap_usd}, pool life lebih dulu habis"
        )
    return found


class AlreadyKept(RuntimeError):
    pass


@dataclass(frozen=True)
class Turn:
    wait_seconds: float
    note: str


@contextmanager
def only_keeper(runs_dir: Path, name: str) -> Iterator[None]:
    runs_dir.mkdir(parents=True, exist_ok=True)
    lock = sqlite3.connect(runs_dir / f"{name}.lock", timeout=0, isolation_level=None)
    try:
        try:
            lock.execute("BEGIN EXCLUSIVE")
        except sqlite3.OperationalError:
            raise AlreadyKept(f"{name} sedang dijaga proses lain") from None
        yield
    finally:
        lock.close()


def day_cost(events: list[Event]) -> int:
    bills = [e.payload for e in events if e.kind == "attempt_recorded"]
    return sum(p["reserved_ae"] if p["cost_ae"] is None else p["cost_ae"] for p in bills)


def read_status(path: Path) -> dict[str, Any]:
    file = path / STATUS
    return json.loads(file.read_text(encoding="utf-8")) if file.is_file() else {}


def _safe_reason(error: Exception) -> str:
    if isinstance(error, ValidationError):
        return f"pengaturan tidak sah: {', '.join(sorted({'.'.join(map(str, e['loc'])) for e in error.errors()}))}"
    known = isinstance(error, (LiveNotReady, LedgerError))
    return (str(error) if known else "") or type(error).__name__


class Keeper:
    def __init__(
        self,
        runs_dir: Path,
        name: str,
        seed: int,
        minutes_per_day: float,
        clock: Clock,
        open_access: Callable[[], LiveAccess] | None = None,
        fixture: NaturalFixture | None = None,
        energy_ae: int = 6_000_000,
        log: Callable[[str], None] = print,
    ):
        self.runs_dir, self.path, self.name = runs_dir, runs_dir / name, name
        self.seed, self.interval = seed, timedelta(minutes=float(minutes_per_day))
        self._minutes = minutes_per_day
        self.clock, self.open_access, self.fixture = clock, open_access, fixture
        self.energy_ae, self.log = energy_ae, log
        self.stopping = False
        self._said = ""

    def stop(self, *_: Any) -> None:
        self.stopping = True

    def run(self, turns: int | None = None) -> None:
        with only_keeper(self.runs_dir, self.name):
            while not self.stopping and turns != 0:
                turn = self.turn()
                self._note(turn)
                turns = turns - 1 if turns else turns
                ends = self.clock.monotonic() + turn.wait_seconds
                while not self.stopping and (left := ends - self.clock.monotonic()) > 0:
                    self.clock.sleep(min(LONGEST_NAP, left))

    def turn(self) -> Turn:
        now, status = self.clock.utcnow(), read_status(self.path)
        due = datetime.fromisoformat(status["next_at"]) if status.get("next_at") else now
        if due > now:
            return Turn((due - now).total_seconds(), f"menunggu hari berikutnya sampai {due:%Y-%m-%d %H:%M} UTC")
        try:
            hindrance = self._hindrance()
            return hindrance or self._live_one_day(now)
        except (LiveNotReady, LedgerError, NotSent, DeliveryTimeout, ValueError, OSError) as error:
            return Turn(RETRY_SECONDS, f"tertahan: {_safe_reason(error)}")

    def _hindrance(self) -> Turn | None:
        if self.open_access and (errors := keep_profile(self.open_access().settings, self._minutes).errors):
            return Turn(RETRY_SECONDS, f"tertahan: {'; '.join(errors)}")
        last_cost = 0
        if (self.path / DB_NAME).is_file():
            store = open_store(self.path, self.clock)
            try:
                if store.paused:
                    return Turn(RETRY_SECONDS, "dijeda operator")
                last_cost = day_cost(store.recent(1))
            finally:
                store.close()
        book = self._ledger_path()
        if not book.is_file():
            return None
        ledger = Ledger.read_only(book, self.clock)
        try:
            if ledger.stop_reason:
                return Turn(RETRY_SECONDS, f"pengiriman berhenti: {ledger.stop_reason}")
            cycle = ledger.current_cycle()
            if cycle is None:
                return None
            left = datetime.fromisoformat(cycle["ends_at"]) - self.clock.utcnow()
            if left < CYCLE_MARGIN:
                return Turn(left.total_seconds() + 1, "menunggu siklus biaya berikutnya")
            need = max(LEAST_ROOM_AE, 2 * last_cost)
            room = next(p["usable_ae"] for p in ledger.capacity()["pools"] if p["pool"] == "life")
            if room < need:
                return Turn(RETRY_SECONDS, f"menunggu jatah harian, tersedia {room} Æ dari {need} Æ")
            calls = ledger.calls_left("run", self.name)
            if calls is not None and calls < len(BEINGS):
                ends = datetime.fromisoformat(cycle["ends_at"])
                return Turn(
                    RETRY_SECONDS,
                    f"menunggu kuota panggilan: tersisa {calls} dari {len(BEINGS)} untuk satu hari, "
                    f"siklus berikutnya mulai {ends:%Y-%m-%d %H:%M} UTC",
                )
        finally:
            ledger.close()
        return None

    def _ledger_path(self) -> Path:
        return self.open_access().ledger_path if self.open_access else self.path / LEDGER_NAME

    def _settle_old_bills(self, access: LiveAccess) -> None:
        if not access.ledger_path.is_file():
            return
        ledger = Ledger(access.ledger_path, "live", self.clock)
        try:
            for attempt_id in ledger.pending():
                if ledger.attempt(attempt_id)["status"] == "unknown":
                    reconcile(access, ledger, attempt_id)
        finally:
            ledger.close()

    def _open(self) -> Engine:
        access, observer = self.open_access() if self.open_access else None, daily_observer(self.path)
        if access:
            if missing := access.settings.missing_for_live():
                raise LiveNotReady(f"mode live belum siap: {', '.join(missing)}")
            self._settle_old_bills(access)
        if (self.path / DB_NAME).is_file():
            return reopen(self.path, self.clock, access, observer)
        energy = int(access.settings.run_cap_usd * 1_000_000) if access else self.energy_ae
        config = NaturalConfig(
            seed=self.seed, days=FOREVER_DAYS, mode="live" if access else "fixture", energy_ae=energy, refill="tabungan"
        )
        _, engine = create_natural_run(self.runs_dir, config, self.clock, self.fixture, access, self.name, observer)
        self.log(f"dunia baru {engine.manifest.world_id}, seed {self.seed}")
        return engine

    def _live_one_day(self, now: datetime) -> Turn:
        engine = self._open()
        try:
            before, day = engine.state.log_seq, engine.state.queue[0].day
            while engine.state.queue[0].day == day:
                if self.stopping:
                    return Turn(0, f"hari {day} dihentikan di tengah, dilanjutkan saat hidup lagi")
                engine.next_event()
            engine.store.thin_checkpoints(KEEP_CHECKPOINT_DAYS, CHECKPOINT_EVERY)
            events = engine.store.events(after=before)
            problem = f" · pengamat gagal {engine.observer_error}" if engine.observer_error else ""
        finally:
            engine.close()
        made = [e.payload for e in events if e.kind == "decision_made"]
        refilled = " · jatah siklus baru" if any(e.kind == "energy_refilled" for e in events) else ""
        if release := next((e.payload for e in events if e.kind == "energy_released"), None):
            refilled = f" · jatah periode {release['period']}/30"
        sent = sum(e.kind == "attempt_recorded" for e in events)
        held = [p["reason"] for p in made if p["outcome"] == "budget_denied"]
        personal = held.count("saldo_agent")
        system = f" · tertunda sistem {len(held) - personal}" if len(held) > personal else ""
        self._write({"day": day, "last_at": now.isoformat(), "next_at": (now + self.interval).isoformat()})
        return Turn(
            0,
            f"hari {day} · kesempatan {len(made)} · permintaan {sent} · sah {sum(p['valid'] for p in made)} · "
            f"tertunda energi {personal}{system} · biaya {day_cost(events)} Æ{refilled}{problem}",
        )

    def _note(self, turn: Turn) -> None:
        if turn.note != self._said:
            self.log(turn.note)
        self._said = turn.note
        if self.path.is_dir():
            self._write({"note": turn.note, "noted_at": self.clock.utcnow().isoformat()})

    def _write(self, changes: dict[str, Any]) -> None:
        fresh = self.path / f"{STATUS}.baru"
        text = json.dumps(read_status(self.path) | changes, ensure_ascii=False, indent=1) + "\n"
        fresh.write_text(text, encoding="utf-8", newline="\n")
        os.replace(fresh, self.path / STATUS)
