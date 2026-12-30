from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal

from .clock import Clock, SystemClock
from .models import RunManifest, TokenLimits, Usage
from .pricing import PriceError, PriceVersion, actual_cost_ae, max_cost_ae, usd_to_ae

LedgerKind = Literal["live", "fixture"]
Scope = Literal["pool", "world", "run", "agent"]

_PARENT = {"pool": "cycle", "world": "cycle", "run": "world", "agent": "world"}
_SCOPE_COLUMN = {"pool": "pool", "world": "world_id", "run": "run_id", "agent": "owner_id"}

_SCHEMA = """
CREATE TABLE IF NOT EXISTS control (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS cycles (
    cycle_id TEXT PRIMARY KEY,
    starts_at TEXT NOT NULL,
    ends_at TEXT NOT NULL,
    cap_ae INTEGER NOT NULL CHECK (cap_ae >= 0)
);
CREATE TABLE IF NOT EXISTS allocations (
    cycle_id TEXT NOT NULL REFERENCES cycles,
    scope TEXT NOT NULL,
    owner TEXT NOT NULL,
    parent TEXT NOT NULL,
    limit_ae INTEGER NOT NULL CHECK (limit_ae >= 0),
    daily_release_ae INTEGER,
    max_calls INTEGER,
    PRIMARY KEY (cycle_id, scope, owner)
);
CREATE TABLE IF NOT EXISTS savings (
    cycle_id TEXT NOT NULL REFERENCES cycles,
    world TEXT NOT NULL,
    share_ae INTEGER NOT NULL CHECK (share_ae >= 0),
    PRIMARY KEY (cycle_id, world)
);
CREATE TABLE IF NOT EXISTS price_versions (pricing_version TEXT PRIMARY KEY, body TEXT NOT NULL, added_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS reservations (
    attempt_id TEXT PRIMARY KEY,
    decision_id TEXT NOT NULL,
    cycle_id TEXT NOT NULL REFERENCES cycles,
    pool TEXT NOT NULL,
    world_id TEXT NOT NULL,
    run_id TEXT NOT NULL,
    owner_id TEXT NOT NULL,
    pricing_version TEXT NOT NULL REFERENCES price_versions,
    reserved_ae INTEGER NOT NULL CHECK (reserved_ae >= 0),
    status TEXT NOT NULL CHECK (status IN ('reserved', 'sent', 'unknown', 'settled', 'released'))
);
CREATE TABLE IF NOT EXISTS settlements (
    attempt_id TEXT PRIMARY KEY REFERENCES reservations,
    actual_ae INTEGER NOT NULL CHECK (actual_ae >= 0),
    provider_bill_id TEXT UNIQUE,
    usage TEXT,
    settled_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS transfers (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    at TEXT NOT NULL,
    cycle_id TEXT NOT NULL REFERENCES cycles,
    giver TEXT NOT NULL,
    receiver TEXT NOT NULL,
    amount_ae INTEGER NOT NULL CHECK (amount_ae > 0),
    reason TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS short_transfers (
    reason TEXT PRIMARY KEY,
    at TEXT NOT NULL,
    requested_ae INTEGER NOT NULL,
    moved_ae INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS transitions (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    at TEXT NOT NULL,
    attempt_id TEXT NOT NULL,
    status TEXT NOT NULL,
    held_ae INTEGER NOT NULL,
    final_ae INTEGER NOT NULL,
    detail TEXT
);
CREATE TABLE IF NOT EXISTS anomalies (
    anomaly_id INTEGER PRIMARY KEY AUTOINCREMENT,
    at TEXT NOT NULL,
    attempt_id TEXT,
    kind TEXT NOT NULL,
    detail TEXT NOT NULL,
    resolution TEXT
);
"""

_SPENT = """
COALESCE(SUM(CASE r.status
    WHEN 'settled' THEN s.actual_ae
    WHEN 'released' THEN 0
    ELSE r.reserved_ae END), 0)
"""


class LedgerError(Exception):
    pass


class Denied(LedgerError):
    def __init__(self, reason: str):
        super().__init__(f"pengiriman ditolak: {reason}")
        self.reason = reason


class DuplicateAttempt(LedgerError):
    pass


@dataclass(frozen=True)
class AttemptKey:
    attempt_id: str
    decision_id: str
    pool: str
    world_id: str
    run_id: str
    owner_id: str
    billing_cycle: str | None = None


class Ledger:
    def __init__(self, path: Path | str, kind: LedgerKind, clock: Clock | None = None):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.clock = clock or SystemClock()
        self.kind = kind
        self._db = sqlite3.connect(str(path), isolation_level=None)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA synchronous=FULL")
        self._db.execute("PRAGMA foreign_keys=ON")
        self._db.executescript(_SCHEMA)
        self._has_savings = True
        self._db.execute("INSERT OR IGNORE INTO control VALUES ('kind', ?)", (kind,))
        stored = self._control("kind")
        if stored != kind:
            self._db.close()
            raise LedgerError(f"ledger {stored} tidak boleh dibuka sebagai {kind}")

    def close(self) -> None:
        self._db.close()

    @contextmanager
    def _transaction(self) -> Iterator[None]:
        self._db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self._db.execute("COMMIT")
        except BaseException:
            if self._db.in_transaction:
                self._db.execute("ROLLBACK")
            raise

    def _now(self) -> str:
        return self.clock.utcnow().astimezone(UTC).isoformat()

    def _control(self, key: str) -> str | None:
        row = self._db.execute("SELECT value FROM control WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else None

    def _row(self, attempt_id: str) -> sqlite3.Row:
        row = self._db.execute("SELECT * FROM reservations WHERE attempt_id = ?", (attempt_id,)).fetchone()
        if row is None:
            raise LedgerError(f"attempt {attempt_id} tidak dikenal")
        return row

    def open_cycle(self, cycle_id: str, starts_at: datetime, days: int, cap_ae: int) -> None:
        start = starts_at.astimezone(UTC).isoformat()
        end = (starts_at.astimezone(UTC) + timedelta(days=days)).isoformat()
        with self._transaction():
            known = self._db.execute("SELECT cap_ae FROM cycles WHERE cycle_id = ?", (cycle_id,)).fetchone()
            if known:
                if known["cap_ae"] != cap_ae:
                    raise LedgerError(f"batas siklus {cycle_id} sudah ditetapkan {known['cap_ae']} Æ")
                return
            overlap = self._db.execute(
                "SELECT cycle_id FROM cycles WHERE starts_at < ? AND ends_at > ?", (end, start)
            ).fetchone()
            if overlap:
                raise LedgerError(f"siklus {cycle_id} bertumpuk dengan {overlap['cycle_id']}")
            self._db.execute("INSERT INTO cycles VALUES (?, ?, ?, ?)", (cycle_id, start, end, cap_ae))

    def current_cycle(self) -> sqlite3.Row | None:
        now = self._now()
        return self._db.execute("SELECT * FROM cycles WHERE starts_at <= ? AND ends_at > ?", (now, now)).fetchone()

    def allocate(
        self,
        cycle_id: str,
        scope: Scope,
        owner: str,
        limit_ae: int,
        parent: str | None = None,
        daily_release_ae: int | None = None,
        max_calls: int | None = None,
    ) -> None:
        parent_scope = _PARENT[scope]
        parent = cycle_id if parent_scope == "cycle" else parent
        values = (cycle_id, scope, owner, parent, limit_ae, daily_release_ae, max_calls)
        with self._transaction():
            known = self._allocation(cycle_id, scope, owner)
            if known:
                if tuple(known) != values:
                    raise LedgerError(f"alokasi {scope} {owner} sudah ditetapkan")
                return
            if parent_scope == "cycle":
                row = self._db.execute("SELECT cap_ae AS cap FROM cycles WHERE cycle_id = ?", (cycle_id,)).fetchone()
            else:
                row = self._db.execute(
                    "SELECT limit_ae AS cap FROM allocations WHERE cycle_id = ? AND scope = ? AND owner = ?",
                    (cycle_id, parent_scope, parent),
                ).fetchone()
            if row is None:
                raise LedgerError(f"induk {parent_scope} untuk {owner} belum punya alokasi")
            taken = self._db.execute(
                "SELECT COALESCE(SUM(limit_ae), 0) AS total FROM allocations "
                "WHERE cycle_id = ? AND scope = ? AND parent = ?",
                (cycle_id, scope, parent),
            ).fetchone()["total"]
            if taken + limit_ae > row["cap"]:
                cash = self.available() if parent_scope == "cycle" and self.current_cycle() else None
                note = "" if cash is None else f", sedangkan kas siklus masih {cash} Æ. Janji ke dunia lain tidak ditarik otomatis"
                raise LedgerError(
                    f"alokasi {scope} {owner} sebesar {limit_ae} Æ melebihi sisa induk {row['cap'] - taken} Æ{note}"
                )
            self._db.execute("INSERT INTO allocations VALUES (?, ?, ?, ?, ?, ?, ?)", values)

    def _allocation(self, cycle_id: str, scope: str, owner: str) -> sqlite3.Row | None:
        return self._db.execute(
            "SELECT * FROM allocations WHERE cycle_id = ? AND scope = ? AND owner = ?", (cycle_id, scope, owner)
        ).fetchone()

    def register_price(self, price: PriceVersion) -> None:
        body = price.model_dump_json()
        with self._transaction():
            row = self._db.execute(
                "SELECT body FROM price_versions WHERE pricing_version = ?", (price.pricing_version,)
            ).fetchone()
            if row is None:
                self._db.execute(
                    "INSERT INTO price_versions VALUES (?, ?, ?)", (price.pricing_version, body, self._now())
                )
            elif PriceVersion.model_validate_json(row["body"]) != price:
                self._anomaly(None, "price_changed", f"isi {price.pricing_version} berubah tanpa versi baru")

    def _spent(self, cycle_id: str, scope: str | None = None, owner: str | None = None) -> tuple[int, int]:
        where, args = "r.cycle_id = ?", [cycle_id]
        if scope:
            where += f" AND r.{_SCOPE_COLUMN[scope]} = ?"
            args.append(owner)
        row = self._db.execute(
            f"SELECT {_SPENT} AS spent, SUM(r.status != 'released') AS calls "
            f"FROM reservations r LEFT JOIN settlements s USING (attempt_id) WHERE {where}",
            args,
        ).fetchone()
        return row["spent"], row["calls"] or 0

    def allocate_savings(self, cycle_id: str, world: str, agents: tuple[str, ...], cap: int) -> None:
        owners = [f"{world}/{agent}" for agent in agents]
        with self._transaction():
            cycle = self.current_cycle()
            parent = self._allocation(cycle_id, "world", world)
            if not cycle or cycle["cycle_id"] != cycle_id or not parent or not 0 <= cap <= parent["limit_ae"]:
                raise LedgerError("alokasi tabungan di luar batas dunia aktif")
            if not owners or len(set(owners)) != len(owners):
                raise LedgerError("pemilik tabungan tidak sah")
            previous = self._db.execute(
                "SELECT s.cycle_id FROM savings s JOIN cycles c USING (cycle_id) "
                "WHERE s.world = ? AND c.ends_at <= ? ORDER BY c.ends_at DESC LIMIT 1",
                (world, cycle["starts_at"]),
            ).fetchone()
            saved = dict.fromkeys(owners, 0)
            if previous:
                old = previous["cycle_id"]
                if self._db.execute(
                    "SELECT 1 FROM reservations WHERE cycle_id = ? AND world_id = ? "
                    "AND status IN ('reserved', 'sent', 'unknown') LIMIT 1", (old, world)
                ).fetchone():
                    raise LedgerError("tabungan menunggu tagihan siklus sebelumnya")
                for owner in owners:
                    prior = self._allocation(old, "agent", owner)
                    if prior is None:
                        raise LedgerError(f"alokasi lama {owner} tidak tersedia")
                    left = prior["limit_ae"] - self._spent(old, "agent", owner)[0]
                    saved[owner] = min(cap // len(owners), max(0, left))
            share = (cap - sum(saved.values())) // len(owners)
            limits = {owner: amount + share for owner, amount in saved.items()}
            existing = dict(self._db.execute(
                "SELECT owner, limit_ae FROM allocations WHERE cycle_id = ? AND scope = 'agent' AND parent = ?",
                (cycle_id, world),
            ))
            if existing:
                if existing != limits or self._savings_share(cycle_id, world) != share:
                    raise LedgerError("alokasi tabungan sudah ditetapkan dengan isi berbeda")
                return
            self._db.execute("INSERT INTO savings VALUES (?, ?, ?)", (cycle_id, world, share))
            self._db.executemany(
                "INSERT INTO allocations VALUES (?, 'agent', ?, ?, ?, NULL, NULL)",
                [(cycle_id, owner, world, amount) for owner, amount in limits.items()],
            )

    def _savings_share(self, cycle_id: str, world: str) -> int | None:
        if not self._has_savings:
            return None
        row = self._db.execute(
            "SELECT share_ae FROM savings WHERE cycle_id = ? AND world = ?", (cycle_id, world)
        ).fetchone()
        return row[0] if row else None

    def _period(self, cycle: sqlite3.Row) -> tuple[int, int]:
        start = datetime.fromisoformat(cycle["starts_at"])
        days = (datetime.fromisoformat(cycle["ends_at"]) - start).days
        return min(days, (self.clock.utcnow() - start).days + 1), days

    def savings(self, world: str) -> dict[str, Any]:
        cycle = self.current_cycle()
        if not cycle or (share := self._savings_share(cycle["cycle_id"], world)) is None:
            raise LedgerError("jadwal tabungan tidak tersedia")
        cycle_id = cycle["cycle_id"]
        period, days = self._period(cycle)
        saved, energy = {}, {}
        for row in self._db.execute(
            "SELECT owner, limit_ae FROM allocations WHERE cycle_id = ? AND scope = 'agent' AND parent = ?",
            (cycle_id, world),
        ):
            owner = row["owner"]
            agent = owner.removeprefix(f"{world}/")
            saved[agent] = row["limit_ae"] - share
            spent = self._spent(cycle_id, "agent", owner)[0]
            energy[agent] = max(0, saved[agent] + share * period // days - spent)
        return {"cycle_id": cycle_id, "period": period, "share_ae": share, "saved": saved, "energy": energy}

    def _released_limit(self, cycle: sqlite3.Row, allocation: sqlite3.Row) -> int:
        if allocation["scope"] == "agent":
            if (share := self._savings_share(cycle["cycle_id"], allocation["parent"])) is not None:
                period, days = self._period(cycle)
                return allocation["limit_ae"] - share + share * period // days
            return allocation["limit_ae"] + self._transferred(cycle["cycle_id"], allocation["owner"])
        if allocation["daily_release_ae"] is None:
            return allocation["limit_ae"]
        elapsed = self.clock.utcnow().astimezone(UTC) - datetime.fromisoformat(cycle["starts_at"])
        return min(allocation["limit_ae"], allocation["daily_release_ae"] * (elapsed.days + 1))

    def _transferred(self, cycle_id: str, owner: str) -> int:
        row = self._db.execute(
            "SELECT COALESCE(SUM(CASE WHEN receiver = ? THEN amount_ae ELSE -amount_ae END), 0) AS net "
            "FROM transfers WHERE cycle_id = ? AND (giver = ? OR receiver = ?)",
            (owner, cycle_id, owner, owner),
        ).fetchone()
        return row["net"]

    def funded_elsewhere(self, world_id: str, cycle_id: str) -> bool:
        return bool(
            self._db.execute(
                "SELECT 1 FROM allocations WHERE scope = 'world' AND owner = ? AND cycle_id != ?", (world_id, cycle_id)
            ).fetchone()
        )

    def adopt(self, world_id: str, owner: str) -> None:
        cycle = self.current_cycle()
        if cycle is None:
            raise LedgerError("tidak ada siklus aktif")
        self.allocate(cycle["cycle_id"], "agent", owner, 0, parent=world_id)

    def _repeated(self, giver: str, receiver: str, amount_ae: int, reason: str) -> bool:
        done = self._db.execute("SELECT * FROM transfers WHERE reason = ?", (reason,)).fetchone()
        short = self._db.execute("SELECT * FROM short_transfers WHERE reason = ?", (reason,)).fetchone()
        if done is None and short is None:
            return False
        asked = short["requested_ae"] if short else done["amount_ae"]
        if asked != amount_ae or (done and (done["giver"], done["receiver"]) != (giver, receiver)):
            raise LedgerError(f"transfer {reason} sudah tercatat dengan isi berbeda, periksa dunia dan ledger")
        return True

    def transfer(self, giver: str, receiver: str, amount_ae: int, reason: str, allow_short: bool = False) -> None:
        with self._transaction():
            if self._repeated(giver, receiver, amount_ae, reason):
                return
            cycle = self.current_cycle()
            if cycle is None:
                raise LedgerError("tidak ada siklus aktif")
            sides = [self._allocation(cycle["cycle_id"], "agent", owner) for owner in (giver, receiver)]
            if giver == receiver or None in sides or sides[0]["parent"] != sides[1]["parent"]:
                raise LedgerError("realokasi hanya antar warga di dunia yang sama")
            if self._savings_share(cycle["cycle_id"], sides[0]["parent"]) is not None:
                raise LedgerError("tabungan individu tidak dapat dipindahkan")
            free = max(0, self.available("agent", giver))
            if amount_ae < 1 or (amount_ae > free and not allow_short):
                raise LedgerError(f"{giver} tidak punya {amount_ae} Æ yang bebas")
            if amount_ae > free:
                self._db.execute(
                    "INSERT INTO short_transfers VALUES (?, ?, ?, ?)", (reason, self._now(), amount_ae, free)
                )
                amount_ae = free
            if not amount_ae:
                return
            self._db.execute(
                "INSERT INTO transfers (at, cycle_id, giver, receiver, amount_ae, reason) VALUES (?, ?, ?, ?, ?, ?)",
                (self._now(), cycle["cycle_id"], giver, receiver, amount_ae, reason),
            )

    def available(self, scope: Scope | None = None, owner: str | None = None) -> int:
        cycle = self.current_cycle()
        if cycle is None:
            return 0
        if scope is None:
            return cycle["cap_ae"] - self._spent(cycle["cycle_id"])[0]
        allocation = self._allocation(cycle["cycle_id"], scope, owner)
        if allocation is None:
            return 0
        return self._released_limit(cycle, allocation) - self._spent(cycle["cycle_id"], scope, owner)[0]

    def granted(self, scope: Scope, owner: str) -> dict[str, Any] | None:
        cycle = self.current_cycle()
        row = self._allocation(cycle["cycle_id"], scope, owner) if cycle else None
        return dict(row) if row else None

    def calls_left(self, scope: Scope, owner: str) -> int | None:
        cycle = self.current_cycle()
        if cycle is None:
            return None
        allocation = self._allocation(cycle["cycle_id"], scope, owner)
        if allocation is None or allocation["max_calls"] is None:
            return None
        return allocation["max_calls"] - self._spent(cycle["cycle_id"], scope, owner)[1]

    def capacity(self) -> dict[str, Any] | None:
        cycle = self.current_cycle()
        if cycle is None:
            return None
        cycle_id, spent = cycle["cycle_id"], self._spent(cycle["cycle_id"])[0]
        promised = self._db.execute(
            "SELECT COALESCE(SUM(limit_ae), 0) AS total FROM allocations WHERE cycle_id = ? AND scope = 'world'", (cycle_id,)
        ).fetchone()["total"]
        pools = [
            {
                "pool": row["owner"],
                "limit_ae": row["limit_ae"],
                "released_ae": self._released_limit(cycle, row),
                "usable_ae": max(0, min(self.available("pool", row["owner"]), cycle["cap_ae"] - spent)),
            }
            for row in self._db.execute(
                "SELECT * FROM allocations WHERE cycle_id = ? AND scope = 'pool' ORDER BY rowid", (cycle_id,)
            ).fetchall()
        ]
        return {
            "cycle_id": cycle_id,
            "cap_ae": cycle["cap_ae"],
            "cash_ae": cycle["cap_ae"] - spent,
            "promised_ae": promised,
            "unpromised_ae": cycle["cap_ae"] - promised,
            "pools": pools,
        }

    def tightest(self, pool: str, world: str, run: str, agent: str) -> tuple[str, int]:
        owners: dict[Scope, str] = {"pool": pool, "world": world, "run": run, "agent": agent}
        rooms = {"siklus": self.available(), **{scope: self.available(scope, owner) for scope, owner in owners.items()}}
        name = min(rooms, key=lambda key: rooms[key])
        return name, max(0, rooms[name])

    def reserve(self, key: AttemptKey, price: PriceVersion, limits: TokenLimits) -> int:
        self.register_price(price)
        with self._transaction():
            if self._db.execute("SELECT 1 FROM reservations WHERE attempt_id = ?", (key.attempt_id,)).fetchone():
                raise DuplicateAttempt(f"attempt {key.attempt_id} sudah pernah dicatat")
            if self._control("stop_paid"):
                raise Denied("stop_paid")
            cycle = self.current_cycle()
            if cycle is None:
                raise Denied("tidak_ada_siklus")
            if key.billing_cycle is not None and key.billing_cycle != cycle["cycle_id"]:
                raise Denied("siklus_pengamatan_berakhir")
            try:
                amount = max_cost_ae(price, limits)
            except PriceError:
                raise Denied("harga_tidak_terukur") from None
            if amount > self.available():
                raise Denied("saldo_global")
            owners = {"pool": key.pool, "world": key.world_id, "run": key.run_id, "agent": key.owner_id}
            for scope, owner in owners.items():
                allocation = self._allocation(cycle["cycle_id"], scope, owner)
                if allocation is None:
                    raise Denied(f"alokasi_{scope}")
                spent, calls = self._spent(cycle["cycle_id"], scope, owner)
                if spent + amount > self._released_limit(cycle, allocation):
                    raise Denied(f"saldo_{scope}")
                if allocation["max_calls"] is not None and calls >= allocation["max_calls"]:
                    raise Denied(f"jumlah_panggilan_{scope}")
            self._db.execute(
                "INSERT INTO reservations VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'reserved')",
                (
                    key.attempt_id,
                    key.decision_id,
                    cycle["cycle_id"],
                    key.pool,
                    key.world_id,
                    key.run_id,
                    key.owner_id,
                    price.pricing_version,
                    amount,
                ),
            )
            self._log(key.attempt_id, "reserved", amount, 0, None)
            return amount

    def _log(self, attempt_id: str, status: str, held: int, final: int, detail: str | None) -> None:
        self._db.execute(
            "INSERT INTO transitions (at, attempt_id, status, held_ae, final_ae, detail) VALUES (?, ?, ?, ?, ?, ?)",
            (self._now(), attempt_id, status, held, final, detail),
        )

    def _move(self, row: sqlite3.Row, status: str, held: int, final: int, detail: str | None = None) -> None:
        self._db.execute("UPDATE reservations SET status = ? WHERE attempt_id = ?", (status, row["attempt_id"]))
        self._log(row["attempt_id"], status, held, final, detail)

    def _anomaly(self, attempt_id: str | None, kind: str, detail: str) -> None:
        self._db.execute(
            "INSERT INTO anomalies (at, attempt_id, kind, detail) VALUES (?, ?, ?, ?)",
            (self._now(), attempt_id, kind, detail),
        )
        self._db.execute("INSERT OR IGNORE INTO control VALUES ('stop_paid', ?)", (f"anomali {kind}",))

    def mark_sent(self, attempt_id: str) -> None:
        with self._transaction():
            row = self._row(attempt_id)
            if row["status"] != "reserved":
                raise LedgerError(f"attempt {attempt_id} berstatus {row['status']}, tidak bisa dikirim")
            cycle = self.current_cycle()
            if self._control("stop_paid"):
                reason = "stop_paid"
            elif cycle is None or cycle["cycle_id"] != row["cycle_id"]:
                reason = "siklus_berganti"
            else:
                self._move(row, "sent", row["reserved_ae"], 0)
                return
            self._move(row, "released", 0, 0, f"{reason} sebelum kirim")
        raise Denied(reason)

    def hold(self, attempt_id: str, reason: str, anomaly: bool = False) -> None:
        with self._transaction():
            row = self._row(attempt_id)
            if row["status"] == "sent":
                self._move(row, "unknown", row["reserved_ae"], 0, reason)
            elif row["status"] != "unknown":
                raise LedgerError(f"attempt {attempt_id} berstatus {row['status']}, tidak bisa ditahan")
            if anomaly:
                self._anomaly(attempt_id, "metering_missing", reason)

    def settle(
        self,
        attempt_id: str,
        usage: Usage,
        provider_bill_id: str | None = None,
        reported_usd: Decimal | None = None,
        basis: str | None = None,
    ) -> int:
        with self._transaction():
            row = self._row(attempt_id)
            body = self._db.execute(
                "SELECT body FROM price_versions WHERE pricing_version = ?", (row["pricing_version"],)
            ).fetchone()["body"]
            computed = actual_cost_ae(PriceVersion.model_validate_json(body), usage)
            actual = computed if reported_usd is None else usd_to_ae(reported_usd)
            done = self._db.execute("SELECT * FROM settlements WHERE attempt_id = ?", (attempt_id,)).fetchone()
            if done:
                if (done["actual_ae"], done["provider_bill_id"]) != (actual, provider_bill_id):
                    self._anomaly(attempt_id, "settlement_conflict", f"tercatat {done['actual_ae']} Æ, datang {actual} Æ")
                return done["actual_ae"]
            if row["status"] == "reserved":
                raise LedgerError(f"attempt {attempt_id} belum dikirim, tidak bisa diselesaikan")
            if row["status"] == "released":
                self._anomaly(attempt_id, "billed_after_release", f"tagihan {actual} Æ datang setelah dana dilepas")
            if provider_bill_id is not None:
                other = self._db.execute(
                    "SELECT attempt_id FROM settlements WHERE provider_bill_id = ?", (provider_bill_id,)
                ).fetchone()
                if other:
                    self._anomaly(attempt_id, "bill_id_reused", f"tagihan sama dengan {other['attempt_id']}")
                    provider_bill_id = None
            self._db.execute(
                "INSERT INTO settlements VALUES (?, ?, ?, ?, ?)",
                (attempt_id, actual, provider_bill_id, usage.model_dump_json(), self._now()),
            )
            self._move(row, "settled", 0, actual, basis)
            if actual != computed:
                self._anomaly(attempt_id, "cost_mismatch", f"provider {actual} Æ, hitungan tarif {computed} Æ")
            if actual > row["reserved_ae"]:
                self._anomaly(attempt_id, "over_reservation", f"reservasi {row['reserved_ae']} Æ, aktual {actual} Æ")
            return actual

    def release(self, attempt_id: str, evidence: str | None = None) -> None:
        with self._transaction():
            row = self._row(attempt_id)
            if row["status"] == "released":
                return
            if row["status"] == "settled" or (row["status"] != "reserved" and not evidence):
                raise LedgerError(f"attempt {attempt_id} berstatus {row['status']}, butuh bukti tidak ditagih")
            self._move(row, "released", 0, 0, evidence)

    def recover(self, run_id: str) -> None:
        with self._transaction():
            rows = self._db.execute(
                "SELECT * FROM reservations WHERE run_id = ? AND status IN ('reserved', 'sent')", (run_id,)
            ).fetchall()
            for row in rows:
                if row["status"] == "sent":
                    self._move(row, "unknown", row["reserved_ae"], 0, "proses berhenti setelah kirim")
                else:
                    self._move(row, "released", 0, 0, "proses berhenti sebelum kirim")

    def attempt(self, attempt_id: str) -> dict[str, Any] | None:
        row = self._db.execute(
            "SELECT r.*, s.actual_ae FROM reservations r LEFT JOIN settlements s USING (attempt_id) WHERE attempt_id = ?",
            (attempt_id,),
        ).fetchone()
        return dict(row) if row else None

    def tokens(self, run_id: str) -> tuple[int, int]:
        """Token yang tercatat, dan jumlah permintaan yang tokennya belum diketahui."""
        counted = self._db.execute(
            "SELECT COALESCE(SUM(json_extract(s.usage, '$.input_tokens') + json_extract(s.usage, '$.cached_input_tokens') "
            "+ json_extract(s.usage, '$.cache_write_tokens') + json_extract(s.usage, '$.output_tokens')), 0) AS total "
            "FROM settlements s JOIN reservations r USING (attempt_id) WHERE r.run_id = ?", (run_id,)
        ).fetchone()["total"]
        doubtful = self._db.execute(
            "SELECT COUNT(*) AS total FROM reservations r LEFT JOIN settlements s USING (attempt_id) WHERE r.run_id = ? "
            "AND (r.status IN ('reserved', 'sent', 'unknown') OR (r.status = 'settled' AND s.usage IS NULL))", (run_id,)
        ).fetchone()["total"]
        return counted, doubtful

    @property
    def stop_reason(self) -> str | None:
        return self._control("stop_paid")

    def stop_paid(self, reason: str) -> None:
        self._db.execute("INSERT OR IGNORE INTO control VALUES ('stop_paid', ?)", (reason,))

    def allow_paid(self) -> None:
        with self._transaction():
            if self._db.execute("SELECT 1 FROM anomalies WHERE resolution IS NULL").fetchone():
                raise LedgerError("masih ada anomali yang belum diselesaikan")
            self._db.execute("DELETE FROM control WHERE key = 'stop_paid'")

    def revoke(self, right: str, reason: str) -> None:
        self._db.execute("INSERT OR IGNORE INTO control VALUES (?, ?)", (f"dicabut:{right}", reason))

    def revoked(self, right: str) -> str | None:
        return self._control(f"dicabut:{right}")

    def pending(self) -> list[str]:
        rows = self._db.execute("SELECT attempt_id FROM reservations WHERE status IN ('reserved', 'sent', 'unknown')")
        return [row["attempt_id"] for row in rows]

    def mark_restored(self, source: str) -> None:
        with self._transaction():
            for row in self._db.execute("SELECT * FROM reservations WHERE status IN ('reserved', 'sent')").fetchall():
                self._move(row, "unknown", row["reserved_ae"], 0, "status terakhir saat backup")
            self._anomaly(None, "restored", f"ledger dipulihkan dari {source}, cocokkan dengan provider sebelum live")

    def resolve_anomaly(self, anomaly_id: int, resolution: str) -> None:
        kind = self._db.execute("SELECT kind FROM anomalies WHERE anomaly_id = ?", (anomaly_id,)).fetchone()
        if kind and kind["kind"] == "restored" and (waiting := len(self.pending()) or len(self.audit())):
            raise LedgerError(f"ledger pulihan masih punya {waiting} biaya tanpa status jelas, jalankan reconcile dulu")
        changed = self._db.execute(
            "UPDATE anomalies SET resolution = ? WHERE anomaly_id = ? AND resolution IS NULL", (resolution, anomaly_id)
        )
        if not changed.rowcount:
            raise LedgerError(f"anomali {anomaly_id} tidak ada atau sudah selesai")

    def statement(self) -> dict[str, Any]:
        cycles = []
        for cycle in self._db.execute("SELECT * FROM cycles ORDER BY starts_at").fetchall():
            row = self._db.execute(
                "SELECT COALESCE(SUM(s.actual_ae), 0) AS final, "
                "COALESCE(SUM(CASE WHEN r.status IN ('reserved', 'sent', 'unknown') THEN r.reserved_ae END), 0) AS held "
                "FROM reservations r LEFT JOIN settlements s USING (attempt_id) WHERE r.cycle_id = ?",
                (cycle["cycle_id"],),
            ).fetchone()
            cycles.append(
                {
                    **dict(cycle),
                    "final_ae": row["final"],
                    "held_ae": row["held"],
                    "available_ae": cycle["cap_ae"] - row["final"] - row["held"],
                }
            )
        attempts = self._db.execute(
            "SELECT r.*, s.actual_ae FROM reservations r LEFT JOIN settlements s USING (attempt_id) ORDER BY r.rowid"
        ).fetchall()
        anomalies = self._db.execute("SELECT * FROM anomalies ORDER BY anomaly_id").fetchall()
        return {
            "kind": self.kind,
            "stop_reason": self.stop_reason,
            "capacity": self.capacity(),
            "cycles": cycles,
            "attempts": [dict(a) for a in attempts],
            "anomalies": [dict(a) for a in anomalies],
        }

    @classmethod
    def read_only(cls, path: Path, clock: Clock | None = None) -> Ledger:
        if not path.is_file():
            raise LedgerError(f"ledger {path} tidak tersedia")
        ledger = cls.__new__(cls)
        ledger.clock = clock or SystemClock()
        ledger._db = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True, isolation_level=None)
        ledger._db.row_factory = sqlite3.Row
        ledger.kind = ledger._control("kind")
        ledger._has_savings = bool(ledger._db.execute("SELECT 1 FROM sqlite_master WHERE name = 'savings'").fetchone())
        return ledger

    def standing(self, run_id: str, cycle_id: str | None = None) -> dict[str, dict[str, Any]]:
        latest = "SELECT {} FROM transitions t WHERE t.attempt_id = r.attempt_id ORDER BY t.seq DESC LIMIT 1"
        rows = self._db.execute(
            f"SELECT r.attempt_id, r.status, r.reserved_ae, s.actual_ae, ({latest.format('t.at')}) AS updated_at, "
            f"({latest.format('t.detail')}) AS basis "
            "FROM reservations r LEFT JOIN settlements s USING (attempt_id) WHERE r.run_id = ? "
            "AND (? IS NULL OR r.cycle_id = ?) ORDER BY r.rowid",
            (run_id, cycle_id, cycle_id),
        )
        return {
            row["attempt_id"]: {
                "status": row["status"],
                "final_ae": row["actual_ae"] or 0,
                "held_ae": row["reserved_ae"] if row["status"] in ("reserved", "sent", "unknown") else 0,
                "updated_at": row["updated_at"],
                "basis": row["basis"],
            }
            for row in rows
        }

    def audit(self) -> list[str]:
        last: dict[str, sqlite3.Row] = {}
        for row in self._db.execute("SELECT * FROM transitions ORDER BY seq"):
            last[row["attempt_id"]] = row
        problems = []
        for a in self.statement()["attempts"]:
            log = last.pop(a["attempt_id"], None)
            held = a["reserved_ae"] if a["status"] in ("reserved", "sent", "unknown") else 0
            expected = (a["status"], held, a["actual_ae"] or 0)
            found = (log["status"], log["held_ae"], log["final_ae"]) if log else None
            if found != expected:
                problems.append(f"{a['attempt_id']}: log {found}, tabel {expected}")
        return problems + [f"{attempt_id}: hanya ada di log" for attempt_id in last]


ALARM_PERCENTS = (50, 80, 95)


def cost_alarms(statement: dict[str, Any]) -> list[str]:
    alarms = []
    for cycle in statement["cycles"]:
        used = cycle["final_ae"] + cycle["held_ae"]
        passed = [p for p in ALARM_PERCENTS if 100 * used >= p * cycle["cap_ae"]]
        if passed:
            alarms.append(f"siklus {cycle['cycle_id']} sudah memakai {passed[-1]}% batas atau lebih ({used} dari {cycle['cap_ae']} Æ)")
    return alarms


FIXTURE_CYCLE = "contoh"
FIXTURE_CAP_AE = 10_000_000


def fixture_ledger(path: Path | str, manifest: RunManifest, clock: Clock) -> Ledger:
    from .senate import energy_shares
    from .shocks import SUN

    ledger = Ledger(path, "fixture", clock)
    energy = manifest.config.energy_ae
    ledger.open_cycle(FIXTURE_CYCLE, clock.utcnow(), 36_500, FIXTURE_CAP_AE)
    for pool, percent in (("life", 60), ("research", 25), ("reserve", 15)):
        ledger.allocate(FIXTURE_CYCLE, "pool", pool, FIXTURE_CAP_AE * percent // 100)
    if manifest.fork:
        shares = manifest.fork.opening_energy
        energy = sum(shares.values())
    else:
        shares = energy_shares(manifest.config, [h.agent_id for h in manifest.scenario.households])
        if manifest.config.sun:
            shares = {**shares, SUN: energy - sum(shares.values())}
    ledger.allocate(FIXTURE_CYCLE, "world", manifest.world_id, energy)
    ledger.allocate(FIXTURE_CYCLE, "run", manifest.run_id, energy, parent=manifest.world_id)
    for agent_id, share in shares.items():
        ledger.allocate(
            FIXTURE_CYCLE,
            "agent",
            f"{manifest.world_id}/{agent_id}",
            share,
            parent=manifest.world_id,
        )
    return ledger
