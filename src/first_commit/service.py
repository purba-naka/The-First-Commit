from __future__ import annotations

import json
import logging
import os
import secrets
import tempfile
import uuid
from collections.abc import Callable
from decimal import Decimal
from logging.handlers import RotatingFileHandler
from multiprocessing import AuthenticationError
from multiprocessing.connection import Client, Connection, Listener
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from pydantic import ValidationError

from .aether import LedgerError, cost_alarms
from .clock import Clock
from .live import LiveAccess, LiveNotReady, open_live_gateway, open_live_portraits
from .models import Observation, ProviderResult, RunManifest
from .worlds import NATURAL, decode_manifest, decode_observation
from .worlds.natural_types import NaturalManifest

DOOR = Path("private") / "gateway.json"
LOG = Path("private") / "logs" / "gateway.log"
LOG_BYTES = 1_000_000
LOG_FILES = 5
PROTOCOL = 5


class GatewayRefused(ValueError):
    pass


class GatewayMissing(ValueError):
    pass


def open_log(path: Path = LOG) -> logging.Logger:
    path.parent.mkdir(parents=True, exist_ok=True)
    log = logging.getLogger(f"first_commit.gateway.{path}")
    log.setLevel(logging.INFO)
    log.propagate = False
    if not log.handlers:
        handler = RotatingFileHandler(path, maxBytes=LOG_BYTES, backupCount=LOG_FILES, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        log.addHandler(handler)
    return log


def close_log(log: logging.Logger) -> None:
    for handler in list(log.handlers):
        handler.close()
        log.removeHandler(handler)


class GatewayHost:
    def __init__(self, access: LiveAccess, clock: Clock, log: logging.Logger):
        self.access = access
        self.clock = clock
        self.log = log
        self.runs: dict[str, dict[str, Any]] = {}
        self.manifests: dict[str, RunManifest | NaturalManifest] = {}
        self._alarmed: set[str] = set()

    def _provider(self, request: dict[str, Any]) -> Any:
        providers = self.runs.get(request["run_id"], {})
        if request["mind"] not in providers:
            raise GatewayRefused(f"run {request['run_id']} belum dibuka")
        return providers[request["mind"]]

    def _open(self, manifest: RunManifest | NaturalManifest) -> None:
        if manifest.run_id in self.runs:
            raise GatewayRefused(f"run {manifest.run_id} sudah dibuka")
        gateway = open_live_gateway(self.access, manifest, self.clock)
        portraits = None if manifest.world_kind == NATURAL else open_live_portraits(self.access, manifest, gateway)
        self.runs[manifest.run_id] = {"rencana": gateway} | ({"jati": portraits} if portraits else {})
        self.manifests[manifest.run_id] = manifest
        self.log.info("buka %s dunia %s", manifest.run_id, manifest.world_id)

    def _note(self, run_id: str, result: ProviderResult, decision_id: str) -> None:
        attempt = result.attempt
        paid = f"{attempt.billing_status} {attempt.cost_ae} Æ" if attempt else "tanpa kiriman"
        self.log.info("%s %s %s %s", run_id, decision_id, result.outcome, paid)
        ledger = self.runs[run_id]["rencana"].ledger
        for alarm in cost_alarms(ledger.statement()):
            key = alarm.split(" (")[0]
            if key not in self._alarmed:
                self._alarmed.add(key)
                self.log.warning("ALARM %s", alarm)

    def handle(self, request: dict[str, Any]) -> dict[str, Any]:
        op = request.get("op")
        if op == "hello":
            cap = str(self.access.settings.run_cap_usd)
            return {"protocol": PROTOCOL, "model": self.access.settings.model, "run_cap_usd": cap}
        if op == "open":
            self._open(decode_manifest(json.dumps(request["manifest"])))
            return {}
        if op == "close":
            self.close_run(request["run_id"])
            return {}
        if op in ("adopt", "transfer"):
            ledger = self._provider({**request, "mind": "rencana"}).ledger
            getattr(ledger, op)(*request["args"])
            return {}
        if op in ("charges", "cycle", "savings"):
            return {op: getattr(self._provider({**request, "mind": "rencana"}), op)()}
        if op not in ("handles", "decide", "lost"):
            raise GatewayRefused(f"perintah {op} tidak dikenal")
        provider, decision_id = self._provider(request), request["decision_id"]
        if op == "lost":
            result = provider.lost(decision_id)
        else:
            obs = decode_observation(self.manifests[request["run_id"]], json.dumps(request["obs"]))
            if op == "handles":
                return {"handles": provider.handles(decision_id, obs)}
            result = provider.decide(decision_id, obs)
        self._note(request["run_id"], result, decision_id)
        return {"result": result.model_dump(mode="json")}

    def close_run(self, run_id: str) -> None:
        providers = self.runs.pop(run_id, None)
        if providers:
            providers["rencana"].ledger.close()
            self.log.info("tutup %s", run_id)

    def close(self) -> None:
        for run_id in list(self.runs):
            self.close_run(run_id)

    def talk(self, connection: Connection) -> None:
        while True:
            try:
                raw = connection.recv_bytes()
            except (EOFError, OSError):
                return
            try:
                answer = {"ok": True, **self.handle(json.loads(raw))}
            except (GatewayRefused, LiveNotReady, LedgerError, ValidationError, ValueError, KeyError) as error:
                kind = type(error).__name__
                self.log.error("ditolak %s", kind)
                answer = {"ok": False, "error": kind if isinstance(error, ValidationError) else str(error)}
            try:
                connection.send_bytes(json.dumps(answer).encode())
            except (BrokenPipeError, OSError):
                return


def _address() -> str:
    name = f"first-commit-{uuid.uuid4().hex[:12]}"
    return rf"\\.\pipe\{name}" if os.name == "nt" else str(Path(tempfile.gettempdir()) / f"{name}.sock")


def serve(
    host: GatewayHost, door: Path = DOOR, ready: Callable[[str], None] = lambda address: None, once: bool = False
) -> None:
    address, key = _address(), secrets.token_hex(32)
    door.parent.mkdir(parents=True, exist_ok=True)
    with Listener(address, authkey=key.encode()) as listener:
        door.write_text(json.dumps({"address": address, "authkey": key}), encoding="utf-8")
        host.log.info("gateway siap")
        try:
            ready(address)
            while True:
                try:
                    with listener.accept() as connection:
                        host.talk(connection)
                except (AuthenticationError, EOFError, ConnectionError):
                    host.log.error("sambungan tanpa kunci pintu ditolak")
                    continue
                finally:
                    host.close()
                if once:
                    return
        finally:
            door.unlink(missing_ok=True)
            host.log.info("gateway berhenti")


class RemoteLedger:
    kind = "live"

    def __init__(self, access: RemoteAccess, run_id: str):
        self._access, self._run_id = access, run_id

    def _mirror(self, op: str, args: tuple[Any, ...]) -> None:
        if self._access.lost:
            return
        try:
            self._access.ask(op, run_id=self._run_id, args=args)
        except GatewayMissing:
            return

    def adopt(self, *args: Any) -> None:
        self._mirror("adopt", args)

    def transfer(self, *args: Any) -> None:
        self._mirror("transfer", args)

    def close(self) -> None:
        self._access.close_run(self._run_id)


class RemoteGateway:
    source = "api"

    def __init__(self, access: RemoteAccess, run_id: str, mind: str = "rencana"):
        self._access, self._run_id, self._mind = access, run_id, mind
        self.ledger = RemoteLedger(access, run_id)

    def _books(self, op: str) -> Any:
        if self._access.lost:
            return None
        try:
            return self._access.ask(op, run_id=self._run_id)[op]
        except GatewayMissing:
            return None

    def savings(self) -> dict[str, Any]:
        return self._access.ask("savings", run_id=self._run_id)["savings"]

    def cycle(self) -> str | None:
        return self._books("cycle")

    def charges(self) -> dict[str, int]:
        return self._books("charges") or {}

    def portraits(self) -> RemoteGateway:
        return RemoteGateway(self._access, self._run_id, "jati")

    def _ask(self, op: str, decision_id: str, **fields: Any) -> dict[str, Any]:
        return self._access.ask(op, run_id=self._run_id, mind=self._mind, decision_id=decision_id, **fields)

    def handles(self, decision_id: str, obs: Observation) -> bool:
        if self._access.lost:
            return True
        try:
            return self._ask("handles", decision_id, obs=obs.model_dump(mode="json"))["handles"]
        except GatewayMissing:
            return True

    def decide(self, decision_id: str, obs: Observation) -> ProviderResult:
        if self._access.lost:
            return ProviderResult(source="api", outcome="budget_denied", reason="gateway_mati")
        try:
            answer = self._ask("decide", decision_id, obs=obs.model_dump(mode="json"))
        except GatewayMissing:
            return ProviderResult(source="api", outcome="unknown", reason="gateway_terputus")
        return ProviderResult.model_validate_json(json.dumps(answer["result"]))

    def lost(self, decision_id: str) -> ProviderResult:
        answer = self._ask("lost", decision_id)
        return ProviderResult.model_validate_json(json.dumps(answer["result"]))


class RemoteAccess:
    def __init__(self, door: Path = DOOR):
        if not door.is_file():
            raise GatewayMissing("gateway belum berjalan, buka terminal lain dan jalankan first-commit gateway")
        body = json.loads(door.read_text(encoding="utf-8"))
        try:
            self._connection = Client(body["address"], authkey=body["authkey"].encode())
        except (AuthenticationError, OSError, EOFError):
            raise GatewayMissing("gateway tidak menjawab, jalankan ulang first-commit gateway") from None
        self.lost = False
        hello = self.ask("hello")
        if hello["protocol"] != PROTOCOL:
            raise GatewayRefused(f"gateway memakai protokol {hello['protocol']}, engine memakai {PROTOCOL}")
        self.settings = SimpleNamespace(model=hello["model"], run_cap_usd=Decimal(hello["run_cap_usd"]))

    def ask(self, op: str, **fields: Any) -> dict[str, Any]:
        try:
            self._connection.send_bytes(json.dumps({"op": op, **fields}).encode())
            answer = json.loads(self._connection.recv_bytes())
        except (EOFError, OSError):
            self.lost = True
            raise GatewayMissing("gateway terputus") from None
        if not answer.pop("ok"):
            raise GatewayRefused(answer["error"])
        return answer

    def open_run(self, manifest: RunManifest) -> RemoteGateway:
        self.ask("open", manifest=manifest.model_dump(mode="json"))
        return RemoteGateway(self, manifest.run_id)

    def close_run(self, run_id: str) -> None:
        if not self.lost:
            self.ask("close", run_id=run_id)

    def close(self) -> None:
        self._connection.close()
