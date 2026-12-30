"""Router Pupuk untuk dunia natural. Bentuknya seperti OpenAI, tetapi tanpa daftar harga dan tanpa pencarian tagihan."""

from __future__ import annotations

import http.client
import time
from collections.abc import Callable
from decimal import Decimal
from typing import Any
from urllib.parse import urlsplit

from pydantic import SecretStr

from ..models import Usage
from ..worlds.natural_types import NaturalObservation
from . import Reply
from .cosmosin import CosmosinClient, HttpReply, _from_choice, parse_usage, request_key
from .natural import NaturalTransport

PUPUK = "pupuk"
PUPUK_ADAPTER = "pupuk-1"
COOL_SECONDS = 900
COST_STEP = Decimal("1e-10")

QUOTA_CODES = frozenset({"grant_limit_reached", "upstream_quota_exhausted", "upstream_rate_limited"})
CLOSED_CODES = frozenset({"upstream_auth_revoked", "model_unavailable"})
REJECTED = frozenset({400, 401, 403, 404})


def pupuk_host(url: str) -> tuple[str, int | None]:
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname or parts.path.rstrip("/") != "/v1" or parts.query or parts.username:
        raise ValueError("PUPUK_URL harus berbentuk https://NAMA/v1")
    return parts.hostname, parts.port


class PupukClient(CosmosinClient):
    provider_id = PUPUK
    _cool_until = 0.0

    def __init__(
        self, api_key: SecretStr | None, url: str, connect: Callable[[float], http.client.HTTPConnection] | None = None, **options: Any
    ):
        host, port = pupuk_host(url)
        super().__init__(api_key, connect or (lambda timeout: http.client.HTTPSConnection(host, port, timeout=timeout)), **options)

    def request(self, method: str, path: str, body: bytes | None = None, headers: dict[str, str] | None = None) -> HttpReply:
        if method != "GET":
            raise ValueError("Pupuk hanya dipakai dunia natural")
        return super().request(method, path, body, headers)

    def complete(self, body: bytes, headers: dict[str, str]) -> Reply:
        self._next_post = max(self._next_post, PupukClient._cool_until)
        answer = super().request("POST", "/v1/chat/completions", body, headers)
        reply, pause = interpret_pupuk(answer)
        if pause:
            PupukClient._cool_until = self._next_post = max(self._next_post, time.monotonic() + pause)
        return reply

    @staticmethod
    def cooling() -> float:
        """Detik sampai router boleh dicoba lagi. Bertahan selama proses hidup, melewati klien yang berganti."""
        return max(0.0, PupukClient._cool_until - time.monotonic())


def _pause(error: Any) -> int:
    asked = error.get("retry_after") if isinstance(error, dict) else None
    return max(COOL_SECONDS, asked) if type(asked) is int else COOL_SECONDS


def interpret_pupuk(answer: HttpReply) -> tuple[Reply, int]:
    """Jawaban dan jeda sebelum mencoba lagi. Penolakan router yang dikenal tidak pernah sampai ke model, jadi nol token."""
    body = answer.json()
    known = body if isinstance(body, dict) else {}
    error = known.get("error")
    if answer.status == 200 and error is None:
        usage, cost = parse_usage(known)
        reply = _from_choice(known, usage)
        version, name = known.get("model"), known.get("id")
        name = name if isinstance(name, str) else None
        return reply.model_copy(
            update={
                "reported_usd": None if cost is None else cost.quantize(COST_STEP),
                "billing_basis": "metering" if usage else "tanpa_metering",
                "halt": "biaya_tidak_dilaporkan" if usage and cost is None else None,
                "model_version": version if isinstance(version, str) else None,
                "bill_id": name,
                "provider_request_id": name,
            }
        ), 0
    code = error.get("code") if isinstance(error, dict) else None
    free = {"usage": Usage(), "billing_basis": "ditolak_router_sebelum_model", "failed": True}
    if code in QUOTA_CODES:
        return Reply(outcome="rate_limited", reason=code, **free), _pause(error)
    if code in CLOSED_CODES:
        return Reply(outcome="unavailable", reason=code, **free), _pause(error)
    reason = f"http_{answer.status}"
    if answer.status in REJECTED and isinstance(error, dict):
        return Reply(outcome="unavailable", reason=reason, halt=reason, **free), 0
    return Reply(outcome="unavailable", reason=reason, failed=True), 0


class PupukTransport(NaturalTransport):
    adapter_version = PUPUK_ADAPTER

    def send(self, attempt_id: str, obs: NaturalObservation) -> Reply:
        key = request_key(attempt_id)
        reply = self.client.complete(self.body(obs), {"Idempotency-Key": key, "x-request-id": key})
        if reply.model_version and reply.model_version != self.price.model_id:
            return reply.model_copy(update={"halt": "model_version_changed", "outcome": "unknown", "decision": None})
        return reply
