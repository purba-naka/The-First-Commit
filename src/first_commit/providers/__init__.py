from __future__ import annotations

from decimal import Decimal
from typing import Any, Protocol

from ..models import Observation, Outcome, ProviderResult, Source, Strict, TokenLimits, Usage
from ..pricing import PriceVersion


class NotSent(Exception):
    pass


class DeliveryTimeout(Exception):
    def __init__(self, request_id: str | None = None):
        super().__init__("hasil pengiriman tidak diketahui")
        self.request_id = request_id


class Reply(Strict):
    outcome: Outcome
    decision: Any = None
    usage: Usage | None = None
    bill_id: str | None = None
    provider_request_id: str | None = None
    reason: str | None = None
    halt: str | None = None
    reported_usd: Decimal | None = None
    model_version: str | None = None
    failed: bool = False
    billing_basis: str | None = None


class Transport(Protocol):
    source: Source
    price: PriceVersion

    def limits(self, obs: Observation) -> TokenLimits: ...

    def handles(self, obs: Observation) -> bool: ...

    def blocks(self, obs: Observation) -> bool: ...

    def send(self, attempt_id: str, obs: Observation) -> Reply: ...


class Provider(Protocol):
    @property
    def source(self) -> Source: ...

    def handles(self, decision_id: str, obs: Observation) -> bool: ...

    def decide(self, decision_id: str, obs: Observation) -> ProviderResult: ...

    def lost(self, decision_id: str) -> ProviderResult: ...
