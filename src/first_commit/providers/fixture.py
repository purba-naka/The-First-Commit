from __future__ import annotations

from datetime import date
from decimal import Decimal

from ..agents import Policy
from ..models import FixtureResponse, Observation, TokenLimits, Usage
from ..pricing import PriceVersion
from . import DeliveryTimeout, NotSent, Reply

FIXTURE_PRICE = PriceVersion(
    pricing_version="contoh-1",
    provider_id="fixture",
    model_id="contoh-murah",
    label="Tarif contoh",
    input_per_mtok=Decimal("0.10"),
    cached_input_per_mtok=Decimal("0.01"),
    cache_write_per_mtok=Decimal("0.10"),
    output_per_mtok=Decimal("1.60"),
    max_output_tokens=1000,
    output_cap_covers_reasoning=True,
    reasoning_can_be_off=True,
    verified_on=date(2026, 12, 24),
    source_url="fixture",
)
PREMIUM_FIXTURE_PRICE = FIXTURE_PRICE.model_copy(
    update={
        "pricing_version": "contoh-premium-1",
        "model_id": "contoh-premium",
        "input_per_mtok": Decimal("1.00"),
        "cache_write_per_mtok": Decimal("1.00"),
        "output_per_mtok": Decimal("16.00"),
    }
)
FIXTURE_LIMITS = TokenLimits(max_input_tokens=1000, max_output_tokens=250)


class FixtureTransport:
    source = "fixture"
    price = FIXTURE_PRICE

    def __init__(self, responses: list[FixtureResponse]):
        self._responses = {(r.agent_id, r.day): r for r in responses}

    def limits(self, obs: Observation) -> TokenLimits:
        return FIXTURE_LIMITS

    def handles(self, obs: Observation) -> bool:
        return (obs.agent_id, obs.day) in self._responses

    def blocks(self, obs: Observation) -> bool:
        return self._responses[obs.agent_id, obs.day].outcome == "local_block"

    def send(self, attempt_id: str, obs: Observation) -> Reply:
        response = self._responses[obs.agent_id, obs.day]
        if not response.sent:
            raise NotSent
        if response.outcome == "unavailable":
            raise DeliveryTimeout
        usage = Usage() if response.outcome == "rate_limited" else response.usage
        return Reply(outcome=response.outcome, decision=response.decision, usage=usage, bill_id=f"contoh-{attempt_id}")


class PolicyTransport:
    source = "fixture"

    def __init__(self, policy: Policy, price: PriceVersion = FIXTURE_PRICE):
        self._policy = policy
        self.price = price

    def limits(self, obs: Observation) -> TokenLimits:
        return FIXTURE_LIMITS

    def handles(self, obs: Observation) -> bool:
        return True

    def blocks(self, obs: Observation) -> bool:
        return False

    def send(self, attempt_id: str, obs: Observation) -> Reply:
        return Reply(
            outcome="ok",
            decision=self._policy(obs).model_dump_json(),
            usage=Usage(input_tokens=650, output_tokens=200),
            bill_id=f"contoh-{attempt_id}",
        )
