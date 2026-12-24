from __future__ import annotations

import json
from datetime import date
from decimal import Decimal

from ..agents import Policy
from ..akasha import token_count
from ..dialect import speak, understand
from ..models import FixtureResponse, Observation, TokenLimits, Usage
from ..pricing import PriceVersion
from ..rng import SplitMix64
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


class PortraitTransport:
    source = "fixture"
    price = FIXTURE_PRICE
    wishes = {
        "hemat": "Saya ingin jadi penjaga lumbung yang tidak pernah kehabisan.",
        "sabar": "Saya ingin jadi perencana yang tenang walau pasar panik.",
        "berani": "Saya ingin jadi pedagang yang berani mengambil peluang.",
        "kerja_sama": "Saya ingin jadi tetangga yang bisa diandalkan saat krisis.",
        "ingin_tahu": "Saya ingin jadi penemu cara baru untuk kota ini.",
    }

    def __init__(self, seed: int):
        self._seed = seed

    def limits(self, obs: Observation) -> TokenLimits:
        return FIXTURE_LIMITS

    def handles(self, obs: Observation) -> bool:
        return True

    def blocks(self, obs: Observation) -> bool:
        return False

    def send(self, attempt_id: str, obs: Observation) -> Reply:
        roll = SplitMix64.from_seed(self._seed, f"portrait:{obs.agent_id}:{obs.day}").next() % 100
        strongest = max(self.wishes, key=lambda trait: (obs.traits.get(trait, 0), trait))
        text: str | None = self.wishes[strongest]
        if obs.portrait and roll < 50:
            text = obs.portrait
        elif obs.portrait and roll >= 80:
            text = None
        return Reply(
            outcome="ok",
            decision=json.dumps({"jati_diri": text}, ensure_ascii=False),
            usage=Usage(input_tokens=300, output_tokens=40),
            bill_id=f"contoh-{attempt_id}",
        )


CIVIC_LIMITS = TokenLimits(max_input_tokens=300, max_output_tokens=30)


class CivicTransport:
    source = "fixture"
    price = FIXTURE_PRICE

    def limits(self, obs: Observation) -> TokenLimits:
        return CIVIC_LIMITS

    def handles(self, obs: Observation) -> bool:
        return True

    def blocks(self, obs: Observation) -> bool:
        return False

    def send(self, attempt_id: str, obs: Observation) -> Reply:
        c, sharing, curiosity = obs.civic, obs.traits["kerja_sama"], obs.traits["ingin_tahu"]
        poor = c["energy"] < c["average_energy"]
        if c["stage"] == "membership":
            burden = c["paid_dues"] - c["received"]
            answer = {"join": sharing >= 400 or poor if burden <= 0 else sharing >= 600 or poor}
        elif c["stage"] == "proposal":
            best = max(("equal", "merit", "need"), key=lambda rule: (c[f"share_if_{rule}"], rule))
            wish = {"rule": "need" if sharing >= 700 else best, "percent": 100}
            answer = {"propose": wish if curiosity >= 500 else None}
        else:
            fair = c["treasury"] // max(1, c["members"])
            answer = {
                "votes": {
                    p["id"]: "yes" if 10 * p["your_share"] >= 9 * fair or (sharing >= 700 and p["rule"] != "merit") else "no"
                    for p in c["proposals"]
                }
            }
        return Reply(
            outcome="ok",
            decision=json.dumps(answer),
            usage=Usage(input_tokens=200, output_tokens=20),
            bill_id=f"contoh-{attempt_id}",
        )


WORD_LIMITS = TokenLimits(max_input_tokens=27, max_output_tokens=27)
WORD_PRICES = {
    "murah": FIXTURE_PRICE.model_copy(update={"pricing_version": "contoh-kata-murah-1"}),
    "mahal": FIXTURE_PRICE.model_copy(
        update={
            "pricing_version": "contoh-kata-mahal-1",
            "input_per_mtok": Decimal("2.00"),
            "cache_write_per_mtok": Decimal("2.00"),
            "output_per_mtok": Decimal("32.00"),
        }
    ),
}


class LanguageTransport:
    source = "fixture"

    def __init__(self, seed: int, cost: str):
        self._seed = seed
        self.price = WORD_PRICES[cost]

    def limits(self, obs: Observation) -> TokenLimits:
        return WORD_LIMITS

    def handles(self, obs: Observation) -> bool:
        return True

    def blocks(self, obs: Observation) -> bool:
        return False

    def send(self, attempt_id: str, obs: Observation) -> Reply:
        context = obs.speech
        stage = f"{context['stage']}:{context.get('retry', False)}:{context.get('text', '')}"
        rng = SplitMix64.from_seed(self._seed, f"words:{obs.agent_id}:{obs.day}:{stage}")
        if context["stage"] == "speak":
            text = speak(context, rng)
            answer, usage = {"ucapan": text}, Usage(output_tokens=token_count(text))
        else:
            answer, usage = {"arti": understand(context, rng)}, Usage(input_tokens=token_count(context["text"]))
        return Reply(outcome="ok", decision=json.dumps(answer), usage=usage, bill_id=f"contoh-{attempt_id}")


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
