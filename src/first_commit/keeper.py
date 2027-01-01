from __future__ import annotations

import json
import os
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from .aether import Ledger, LedgerError
from .backup import Busy, work_lock
from .chronos import LEDGER_NAME, Engine
from .clock import Clock
from .gateway import Gateway, NoTransport
from .live import LiveAccess, LiveNotReady, billing_gaps, natural_mismatch, reconcile
from .models import Event
from .observer import WINDOW_DAYS, daily_observer
from .providers import DeliveryTimeout, NotSent
from .runs import DB_NAME, create_natural_run, open_store, origin_of, reopen
from .settings import PREFIX, Settings, day_minutes
from .store import RunStore
from .token_cap import quality_hold, spent_tokens, token_hold, trouble_pause
from .worlds import NATURAL
from .worlds.natural import MixedRecording
from .worlds.natural_prompt import BOTH_PROMPT
from .worlds.natural_types import BEINGS, NaturalConfig, NaturalFixture

STATUS = "keeper.json"
FOREVER_DAYS = 1_000_000
LEAST_ROOM_AE = 2_500
CYCLE_MARGIN = timedelta(minutes=30)
KEEP_CHECKPOINT_DAYS = WINDOW_DAYS + 5
CHECKPOINT_EVERY = 30
RETRY_SECONDS = 300
LONGEST_NAP = 30
BUSY_SECONDS = 5
CYCLE_MINUTES = 30 * 24 * 60
LIFE_SHARE = Decimal("0.6")
ENERGY_MAX_AE = next(m.le for m in NaturalConfig.model_fields["energy_ae"].metadata if getattr(m, "le", None))
WORLD_MAX_AE = 6_000_000
ESTIMATE_AE = 199


@dataclass(frozen=True)
class KeepProfile:
    minutes: Decimal
    days_per_cycle: int
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def keep_profile(settings: Settings, minutes: Any = None) -> KeepProfile:
    try:
        checked = day_minutes(settings.minutes_per_day if minutes is None else minutes)
    except ValueError as error:
        return KeepProfile(Decimal(0), 0, [str(error)])
    days = int(Decimal(CYCLE_MINUTES) / checked)
    found = KeepProfile(checked, days)
    population, world, cycle = len(BEINGS), settings.run_cap_usd, settings.cycle_cap_usd
    most = ENERGY_MAX_AE if settings.budget_off else WORLD_MAX_AE
    if settings.budget_off:
        found.warnings.append("rem biaya dilepas: tidak ada batas token, hanya hari terakhir dan batas di sisi penyedia")
        if settings.last_day is None:
            found.errors.append("rem biaya dilepas tanpa hari terakhir, isi FIRST_COMMIT_LAST_DAY")
    if world * 1_000_000 > most:
        found.errors.append(f"batas dunia ${world} melebihi batas satu dunia ${Decimal(most) / 1_000_000}")
    if cycle is not None and world > cycle:
        found.errors.append(f"batas dunia ${world} melebihi batas siklus ${cycle}")
    elif cycle is not None and world > cycle * LIFE_SHARE:
        found.warnings.append(f"batas dunia ${world} lebih dari 60% batas siklus ${cycle}, pool life lebih dulu habis")
    if settings.run_cap_calls < population:
        found.errors.append(f"kuota panggilan {settings.run_cap_calls} kurang dari {population}, satu hari pun tidak cukup")
    elif settings.run_cap_calls < population * days:
        found.warnings.append(
            f"kuota panggilan cukup sampai sekitar hari simulasi {settings.run_cap_calls // population} "
            f"dari {days} per siklus, sesudahnya dunia menunggu siklus berikutnya"
        )
    estimate = Decimal(days * population * ESTIMATE_AE) / 1_000_000
    if estimate > world:
        found.warnings.append(
            f"perkiraan biaya satu siklus ${estimate:.2f} ({ESTIMATE_AE} \u00c6 per permintaan dari observasi 30 hari) "
            f"melebihi batas dunia ${world}, energi individu bisa habis sebelum siklus berakhir"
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


def day_decisions(store: RunStore) -> list[str] | None:
    """Keputusan pada hari yang sudah dibuka tetapi belum ditutup. None bila gilirannya belum dibuka."""
    pending = store.events(after=store.checkpoint().log_seq)
    opened = next((e.payload for e in pending if e.kind == "turns_opened"), None)
    return None if opened is None else [t["decision_id"] for t in opened["turns"] if t["eligible"]]


def still_needed(store: RunStore) -> int:
    decisions = day_decisions(store)
    if decisions is None:
        return len(BEINGS)
    return sum(store.journal_entry(decision_id) is None for decision_id in decisions)


def next_due(store: RunStore, interval: timedelta) -> datetime | None:
    """Dihitung dari waktu nyata event di database dunia, jadi ikut selamat saat crash dan pemulihan."""
    times = store.last_day_times()
    if times is None or store.events(after=store.checkpoint().log_seq):
        return None
    opened, closed = map(datetime.fromisoformat, times)
    return opened + interval if closed < opened + interval else closed + interval


def utc(moment: datetime) -> str:
    return f"{moment.astimezone(UTC):%Y-%m-%d %H:%M} UTC"


def ledger_hold(ledger: Ledger, name: str, needed: int, last_cost: int, now: datetime) -> Turn | None:
    if ledger.stop_reason:
        return Turn(RETRY_SECONDS, f"pengiriman berhenti: {ledger.stop_reason}")
    cycle = ledger.current_cycle()
    if cycle is None:
        return None
    ends = datetime.fromisoformat(cycle["ends_at"])
    if ends - now < CYCLE_MARGIN:
        return Turn((ends - now).total_seconds() + 1, "menunggu siklus biaya berikutnya")
    need = max(LEAST_ROOM_AE, 2 * last_cost)
    pools = {p["pool"]: p["usable_ae"] for p in ledger.capacity()["pools"]}
    if pools.get("life", need) < need:
        return Turn(RETRY_SECONDS, f"menunggu jatah harian, tersedia {pools['life']} Æ dari {need} Æ")
    calls = ledger.calls_left("run", name)
    if calls is not None and calls < needed:
        return Turn(
            RETRY_SECONDS,
            f"menunggu kuota panggilan: tersisa {calls} dari {needed} untuk satu hari, siklus berikutnya mulai {utc(ends)}",
        )
    return None


@dataclass
class Outlook:
    """Keadaan yang akan ditemui penjaga. Hanya membaca, tidak mengubah ledger atau dunia."""

    profile: KeepProfile
    wrong: list[str] = field(default_factory=list)
    held: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def outlook(access: LiveAccess, runs_dir: Path, name: str | None, clock: Clock) -> Outlook:
    settings, now = access.settings, clock.utcnow()
    found = Outlook(keep_profile(settings))
    found.notes += found.profile.warnings
    found.wrong += [m for m in settings.missing_for_live() if m != f"{PREFIX}LIVE=on"] + found.profile.errors
    if not settings.live:
        found.held.append(f"pengiriman berbayar mati, {PREFIX}LIVE=on belum diisi")
    needed, last_cost, manifest = len(BEINGS), 0, None
    if name and (runs_dir / name / DB_NAME).is_file():
        with RunStore.read_only(runs_dir / name / DB_NAME) as store:
            manifest = store.manifest()
            if manifest.world_kind != NATURAL or not manifest.config.refill or manifest.config.mode != "live":
                found.wrong.append(f"{name} bukan dunia live yang dijalankan keep")
                return found
            if mismatch := natural_mismatch(settings, manifest):
                found.wrong.append(mismatch)
            if store.paused:
                found.held.append("dijeda operator")
            last_cost, needed = day_cost(store.recent(1)), still_needed(store)
            due = next_due(store, timedelta(minutes=float(found.profile.minutes)))
            found.notes.append(f"{name} sudah ada, hari terakhir yang selesai {store.checkpoint().day}")
            if due and due > now:
                found.notes.append(f"hari berikutnya dibuka {utc(due)}")
    elif name:
        found.notes.append(f"{name} belum ada, akan dibuat dari hari 0")
    if settings.stop_at and now >= settings.stop_at and needed:
        found.held.append(f"jadwal berhenti sudah lewat sejak {utc(settings.stop_at)}")
    if gap := billing_gaps(access.ledger_path, runs_dir):
        found.wrong.append(gap)
    elif access.ledger_path.is_file():
        _check_ledger(found, access, name, manifest, needed, last_cost, clock)
    return found


def _check_ledger(
    found: Outlook, access: LiveAccess, name: str | None, manifest: Any, needed: int, last_cost: int, clock: Clock
) -> None:
    settings = access.settings
    cap, room = (int((usd or 0) * 1_000_000) for usd in (settings.cycle_cap_usd, settings.run_cap_usd))
    ledger = Ledger.read_only(access.ledger_path, clock)
    try:
        found.wrong += [f"ledger tidak konsisten: {problem}" for problem in ledger.audit()[:3]]
        if not needed:
            found.notes.append("hari yang terputus sudah lunas dan akan ditutup tanpa provider")
            if ledger.stop_reason:
                found.held.append(f"pengiriman berhenti: {ledger.stop_reason}")
        elif hold := ledger_hold(ledger, name or "", needed, last_cost, clock.utcnow()):
            found.held.append(hold.note)
        cycle, waiting = ledger.current_cycle(), len(ledger.pending())
        if waiting:
            clear = f"{waiting} biaya belum jelas"
            if cycle is None:
                found.held.append(f"{clear}, tabungan siklus baru menunggu kepastiannya")
            else:
                found.notes.append(f"{clear}, penjaga mencarinya sebelum hari berikutnya")
        if cycle is None:
            return
        if cycle["cap_ae"] != cap:
            found.wrong.append(f"siklus berjalan memakai batas {cycle['cap_ae']} Æ, pengaturan meminta {cap} Æ")
        world = ledger.granted("world", manifest.world_id) if manifest else None
        if world:
            run = ledger.granted("run", manifest.run_id)
            if world["limit_ae"] != room or (run and run["max_calls"] != settings.run_cap_calls):
                found.wrong.append("batas dunia atau kuota panggilan berbeda dari yang sudah ditetapkan pada siklus ini")
        elif (free := ledger.capacity()["unpromised_ae"]) < room:
            text = f"alokasi siklus tersisa {free} Æ, dunia baru meminta {room} Æ"
            (found.held if name else found.notes).append(text)
    finally:
        ledger.close()


def read_status(path: Path) -> dict[str, Any]:
    file = path / STATUS
    try:
        return json.loads(file.read_text(encoding="utf-8")) if file.is_file() else {}
    except ValueError:
        return {}


def _safe_reason(error: Exception) -> str:
    if isinstance(error, ValidationError):
        return f"pengaturan tidak sah: {', '.join(sorted({'.'.join(map(str, e['loc'])) for e in error.errors()}))}"
    known = isinstance(error, (LiveNotReady, LedgerError, MixedRecording))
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
        prompt_version: str = BOTH_PROMPT,
        last_day: int | None = None,
        continue_from: Path | None = None,
    ):
        self.runs_dir, self.path, self.name = runs_dir, runs_dir / name, name
        self.seed, self.interval = seed, timedelta(minutes=float(day_minutes(minutes_per_day)))
        self._minutes, self.prompt_version = minutes_per_day, prompt_version
        self.clock, self.open_access, self.fixture = clock, open_access, fixture
        self.energy_ae, self.log = energy_ae, log
        self.last_day, self.continue_from = last_day, continue_from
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
        try:
            with work_lock(self.runs_dir, 0):
                return self._turn()
        except Busy:
            return Turn(BUSY_SECONDS, "menunggu backup atau penjaga lain selesai")
        except (LiveNotReady, LedgerError, NotSent, DeliveryTimeout, ValueError, LookupError, OSError) as error:
            return Turn(RETRY_SECONDS, f"tertahan: {_safe_reason(error)}")

    def _turn(self) -> Turn:
        now, last_cost, needed = self.clock.utcnow(), 0, len(BEINGS)
        if self.open_access and (gap := billing_gaps(self.open_access().ledger_path, self.runs_dir)):
            return Turn(RETRY_SECONDS, f"tertahan: {gap}")
        if (self.path / DB_NAME).is_file():
            store = open_store(self.path, self.clock)
            try:
                state = store.checkpoint()
                if self.last_day and state.day >= self.last_day and not store.events(after=state.log_seq):
                    return Turn(RETRY_SECONDS, f"selesai: hari terakhir, {state.day}")
                if (due := next_due(store, self.interval)) and due > now:
                    return Turn((due - now).total_seconds(), self._waiting(store, due, now))
                if store.paused:
                    return Turn(RETRY_SECONDS, "dijeda operator")
                last_cost, needed = day_cost(store.recent(1)), still_needed(store)
                if needed and (held := self._trial_hold(store, needed, now)):
                    return held
            finally:
                store.close()
        if not needed:
            return self._close_paid_day()
        return self._hindrance(needed, last_cost) or self._run_day(self._open())

    def _trial_hold(self, store: RunStore, needed: int, now: datetime) -> Turn | None:
        """Hanya untuk dunia dengan batas token atau yang rem biayanya dilepas. Mutu jawaban dan gangguan penyedia tetap dijaga. Dunia lain tidak pernah melewati pemeriksaan ini."""
        access = self.open_access() if self.open_access else None
        settings = access.settings if access else None
        if settings is None or not (settings.token_cap or settings.budget_off) or not access.ledger_path.is_file():
            return None
        ledger, price = Ledger.read_only(access.ledger_path, self.clock), access.settings.price
        try:
            used = spent_tokens(ledger, store.manifest().run_id, price)
        finally:
            ledger.close()
        if not settings.budget_off and (note := token_hold(used, settings.token_cap, needed, price)):
            return Turn(RETRY_SECONDS, note)
        events = store.events()
        if note := quality_hold(events):
            return Turn(RETRY_SECONDS, note)
        times, cooling = store.last_day_times(), getattr(access.client, "cooling", lambda: 0.0)()
        pause = trouble_pause(events, datetime.fromisoformat(times[1]), now) if times else 0.0
        if (wait := max(pause, cooling)) > 0:
            return Turn(min(wait, RETRY_SECONDS) + 1, f"router menolak, dicoba lagi sekitar {utc(now + timedelta(seconds=wait))}")
        return None

    def _waiting(self, store: RunStore, due: datetime, now: datetime) -> str:
        opened = datetime.fromisoformat(store.last_day_times()[0])
        late = "jam server lebih awal daripada catatan hari terakhir, " if opened > now else ""
        return f"{late}menunggu hari berikutnya sampai {utc(due)}"

    def _hindrance(self, needed: int, last_cost: int) -> Turn | None:
        settings, now = self.open_access().settings if self.open_access else None, self.clock.utcnow()
        if settings and (errors := keep_profile(settings, self._minutes).errors):
            return Turn(RETRY_SECONDS, f"tertahan: {'; '.join(errors)}")
        if settings and settings.stop_at and now >= settings.stop_at:
            return Turn(RETRY_SECONDS, f"berhenti terjadwal sejak {utc(settings.stop_at)}")
        if not self._ledger_path().is_file():
            return None
        ledger = Ledger.read_only(self._ledger_path(), self.clock)
        try:
            return ledger_hold(ledger, self.name, needed, last_cost, now)
        finally:
            ledger.close()

    def _close_paid_day(self) -> Turn:
        """Semua permintaan hari ini sudah tercatat. Sisanya dijalankan tanpa provider, siklus atau alokasi baru."""
        access = self.open_access() if self.open_access else None
        if not self._ledger_path().is_file():
            return Turn(RETRY_SECONDS, "tertahan: catatan biaya hari yang terputus tidak ditemukan")
        ledger, store = Ledger(self._ledger_path(), "live" if access else "fixture", self.clock), None
        try:
            if ledger.stop_reason:
                return Turn(RETRY_SECONDS, f"pengiriman berhenti: {ledger.stop_reason}")
            if problems := ledger.audit():
                return Turn(RETRY_SECONDS, f"tertahan: ledger tidak konsisten: {'; '.join(problems[:3])}")
            store = open_store(self.path, self.clock)
            gateway = Gateway(NoTransport("api" if access else "fixture"), ledger, store.manifest())
            if doubt := self._billing_doubt(store, ledger, access):
                return Turn(RETRY_SECONDS, f"tertahan: {doubt}")
            engine = Engine(store, self.clock, provider=gateway, observer=daily_observer(self.path))
            store = ledger = None
            return self._run_day(engine)
        finally:
            for held in (store, ledger):
                if held:
                    held.close()

    def _billing_doubt(self, store: RunStore, ledger: Ledger, access: LiveAccess | None) -> str | None:
        run_id, waiting = store.manifest().run_id, []
        for decision_id in day_decisions(store):
            result = store.journal_entry(decision_id)[1]
            attempt_id = f"{run_id}/{decision_id}-a1"
            row = ledger.attempt(attempt_id)
            if result and result.attempt and row is None:
                return f"biaya {decision_id} tercatat di dunia tetapi tidak ada di ledger"
            if row and row["status"] in ("reserved", "sent", "unknown"):
                waiting.append(attempt_id)
        if access and waiting:
            for attempt_id in waiting:
                reconcile(access, ledger, attempt_id)
            if ledger.stop_reason:
                return f"pengiriman berhenti: {ledger.stop_reason}"
            waiting = [a for a in waiting if ledger.attempt(a)["status"] == "unknown"]
        return f"{len(waiting)} biaya hari yang terputus belum jelas, jalankan reconcile" if waiting else None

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
        origin = origin_of(self.continue_from) if self.continue_from else None
        _, engine = create_natural_run(
            self.runs_dir, config, self.clock, self.fixture, access, self.name, observer, self.prompt_version, origin
        )
        manifest = engine.manifest
        if origin:
            self.log(f"melanjutkan {origin.run_id} ({origin.rules_version}) sesudah hari {origin.day}")
        self.log(f"dunia baru {manifest.world_id}, seed {self.seed}, {manifest.rules_version} {manifest.prompt_version}")
        return engine

    def _run_day(self, engine: Engine) -> Turn:
        try:
            before, day = engine.store.checkpoint().log_seq, engine.state.queue[0].day
            resumed = " · dilanjutkan setelah terputus" if engine.state.log_seq > before else ""
            while engine.state.queue[0].day == day:
                if self.stopping:
                    return Turn(0, f"hari {day} dihentikan di tengah, dilanjutkan saat hidup lagi")
                engine.next_event()
            engine.store.thin_checkpoints(KEEP_CHECKPOINT_DAYS, CHECKPOINT_EVERY)
            events = engine.store.events(after=before)
            problem = f" · pengamat gagal {engine.observer_error}" if engine.observer_error else ""
            due = next_due(engine.store, self.interval)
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
        self._show({"day": day, "last_at": self.clock.utcnow().isoformat(), "next_at": due.isoformat()})
        return Turn(
            0,
            f"hari {day} · kesempatan {len(made)} · permintaan {sent} · sah {sum(p['valid'] for p in made)} · "
            f"{f'tertunda energi {personal}' if personal else 'energi cukup'}{system} · biaya {day_cost(events)} Æ{refilled}{resumed}{problem}",
        )

    def _note(self, turn: Turn) -> None:
        if turn.note != self._said:
            self.log(turn.note)
        self._said = turn.note
        if self.path.is_dir():
            self._show({"note": turn.note, "noted_at": self.clock.utcnow().isoformat()})

    def _show(self, changes: dict[str, Any]) -> None:
        """keeper.json hanya tampilan. Kegagalannya tidak mengubah jadwal atau dunia."""
        try:
            self._write(changes)
        except OSError as error:
            self.log(f"tampilan status gagal ditulis: {type(error).__name__}")

    def _write(self, changes: dict[str, Any]) -> None:
        fresh = self.path / f"{STATUS}.baru"
        text = json.dumps(read_status(self.path) | changes, ensure_ascii=False, indent=1) + "\n"
        fresh.write_text(text, encoding="utf-8", newline="\n")
        os.replace(fresh, self.path / STATUS)
