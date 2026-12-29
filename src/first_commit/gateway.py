from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .aether import AttemptKey, Denied, DuplicateAttempt, Ledger, LedgerError
from .models import Attempt, ContextTrace, Observation, ProviderResult, RunManifest, Source, Usage
from .pricing import consistent_cost, usd_to_ae
from .providers import DeliveryTimeout, NotSent, Reply, Transport

METERED_OUTCOMES = frozenset({"ok", "invalid", "refused", "filtered"})


def processing(reply: Reply) -> str:
    if reply.outcome in ("ok", "invalid", "refused") or (reply.usage and reply.usage.output_tokens):
        return "ya"
    return "tidak" if reply.outcome == "rate_limited" and reply.usage == Usage() else "tidak_pasti"


@dataclass(frozen=True)
class Identity:
    world_id: str
    run_id: str


class NoTransport:
    """Untuk menutup hari yang semua jawabannya sudah tercatat. Tidak bisa mengirim apa pun."""

    def __init__(self, source: Source):
        self.source = source

    def handles(self, obs: Observation) -> bool:
        return True


class Gateway:
    def __init__(
        self,
        transport: Transport,
        ledger: Ledger,
        manifest: RunManifest | Identity,
        pool: str = "life",
        owner: str | None = None,
        label: str = "a1",
    ):
        if (transport.source == "api") != (ledger.kind == "live"):
            raise ValueError(f"transport {transport.source} tidak boleh memakai ledger {ledger.kind}")
        self.transport = transport
        self.ledger = ledger
        self.world_id = manifest.world_id
        self.run_id = manifest.run_id
        self.pool = pool
        self.owner = owner
        self.label = label
        ledger.recover(self.run_id)

    @property
    def source(self) -> Source:
        return self.transport.source

    def handles(self, decision_id: str, obs: Observation) -> bool:
        return self.transport.handles(obs)

    def _ledger_id(self, decision_id: str) -> str:
        return f"{self.run_id}/{decision_id}-{self.label}"

    def _attempt(self, decision_id: str) -> Attempt | None:
        row = self.ledger.attempt(self._ledger_id(decision_id))
        if row is None:
            return None
        status = "unknown" if row["status"] in ("reserved", "sent") else row["status"]
        return Attempt(
            attempt_id=f"{decision_id}-{self.label}",
            billing_status=status,
            reserved_ae=row["reserved_ae"],
            cost_ae={"settled": row["actual_ae"], "released": 0}.get(status),
        )

    def _result(self, decision_id: str, outcome: str, **extra) -> ProviderResult:
        return ProviderResult(source=self.source, outcome=outcome, attempt=self._attempt(decision_id), **extra)

    def savings(self) -> dict[str, Any]:
        return self.ledger.savings(self.world_id)

    def cycle(self) -> str | None:
        now = self.ledger.current_cycle()
        return now["cycle_id"] if now else None

    def charges(self) -> dict[str, int]:
        prefix = f"{self.run_id}/"
        return {
            attempt_id.removeprefix(prefix): now["final_ae"] + now["held_ae"]
            for attempt_id, now in self.ledger.standing(self.run_id, self.cycle()).items()
        }

    def lost(self, decision_id: str) -> ProviderResult:
        return self._result(decision_id, "unknown")

    def _billing_doubt(self, ledger_id: str, reply: Reply) -> str | None:
        if reply.usage is None:
            return f"respons tanpa usage, {reply.billing_basis}" if reply.billing_basis else "respons tanpa usage"
        if not reply.failed or consistent_cost(self.transport.price, reply.usage, reply.reported_usd):
            return None
        reserved = self.ledger.attempt(ledger_id)["reserved_ae"]
        if usd_to_ae(reply.reported_usd) > reserved:
            return None
        return f"biaya ${reply.reported_usd} pada error {reply.reason} bertentangan dengan tarif"

    def decide(self, decision_id: str, obs: Observation) -> ProviderResult:
        if isinstance(self.transport, NoTransport):
            raise LedgerError(f"{decision_id} butuh pengiriman, padahal hari ini hanya boleh ditutup secara lokal")
        if not self.handles(decision_id, obs):
            return ProviderResult(source=self.source, outcome="local_block", reason="pemilik_tanpa_izin_api")

        def trace(delivery: str, processed: str) -> dict[str, ContextTrace]:
            found = getattr(self.transport, "trace", None)
            if found is None:
                return {}
            proof = {"processed": processed, "pricing_version": self.transport.price.pricing_version}
            return {"context": found(obs, delivery).model_copy(update=proof)}

        if self.transport.blocks(obs):
            return ProviderResult(source=self.source, outcome="local_block", **trace("tidak_dikirim", "tidak"))

        ledger_id = self._ledger_id(decision_id)
        key = AttemptKey(
            attempt_id=ledger_id,
            decision_id=decision_id,
            pool=self.pool,
            world_id=self.world_id,
            run_id=self.run_id,
            owner_id=f"{self.world_id}/{self.owner or obs.agent_id}",
            billing_cycle=getattr(obs, "billing_cycle", None),
        )
        try:
            self.ledger.reserve(key, self.transport.price, self.transport.limits(obs))
            self.ledger.mark_sent(ledger_id)
        except DuplicateAttempt:
            return self.lost(decision_id)
        except Denied as denied:
            return self._result(decision_id, "budget_denied", reason=denied.reason, **trace("tidak_dikirim", "tidak"))

        try:
            reply = self.transport.send(ledger_id, obs)
        except NotSent:
            self.ledger.release(ledger_id, "transport memastikan belum terkirim")
            return self._result(decision_id, "unavailable", reason="belum_terkirim", **trace("tidak_dikirim", "tidak"))
        except DeliveryTimeout as timeout:
            self.ledger.hold(ledger_id, "timeout setelah kirim")
            return self._result(
                decision_id,
                "unavailable",
                reason="timeout",
                provider_request_id=timeout.request_id,
                **trace("tidak_pasti", "tidak_pasti"),
            )

        if doubt := self._billing_doubt(ledger_id, reply):
            self.ledger.hold(ledger_id, doubt, anomaly=reply.usage is None and reply.outcome in METERED_OUTCOMES)
        else:
            self.ledger.settle(ledger_id, reply.usage, reply.bill_id, reply.reported_usd, reply.billing_basis)
        if reply.halt:
            self.ledger.stop_paid(f"provider {reply.halt}")
        return self._result(
            decision_id,
            reply.outcome,
            decision=reply.decision,
            reason=reply.reason,
            usage=reply.usage,
            model_version=reply.model_version,
            provider_request_id=reply.provider_request_id,
            **trace("terkirim", processing(reply)),
        )
