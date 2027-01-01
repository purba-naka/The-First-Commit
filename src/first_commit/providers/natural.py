from __future__ import annotations

import hashlib
import json
from decimal import Decimal
from typing import Any

from ..models import ContextTrace, TokenLimits, Usage
from ..pricing import PriceVersion
from ..worlds.natural_prompt import (
    NATURAL_PROMPT,
    RULES_OF_PROMPT,
    build_natural_messages,
    carried_ids,
    max_output,
    option_list,
)
from ..worlds.natural_types import NaturalAnswer, NaturalFixture, NaturalObservation
from . import DeliveryTimeout, NotSent, Reply
from .cosmosin import ADAPTER_VERSION, TEMPLATE_OVERHEAD_TOKENS, CosmosinClient, interpret, request_key
from .fixture import FIXTURE_PRICE
from .natural_demo import invent

NATURAL_FIXTURE_PRICE = FIXTURE_PRICE.model_copy(update={"pricing_version": "contoh-alam-1"})
FIXTURE_ADAPTER = "contoh-alam-1"


def natural_sampling(price: PriceVersion, prompt_version: str = NATURAL_PROMPT) -> dict[str, Any]:
    chosen: dict[str, Any] = {
        "max_tokens": max_output(prompt_version),
        "response_format": "json_object",
        "stream": False,
        "temperature": "bawaan provider",
    }
    return {**chosen, "reasoning_effort": "none"} if price.reasoning_can_be_off else chosen


class _NaturalBody:
    price: PriceVersion
    adapter_version = ADAPTER_VERSION

    def __init__(self, price: PriceVersion, option_order: str, prompt_version: str, seed: int):
        self.price = price
        self._order_seed = seed
        self.prompt_version = prompt_version
        self._option_order = option_order
        self._final: tuple[NaturalObservation, bytes] | None = None

    def handles(self, obs: NaturalObservation) -> bool:
        return True

    def blocks(self, obs: NaturalObservation) -> bool:
        return False

    def body(self, obs: NaturalObservation) -> bytes:
        if self._final is None or self._final[0] is not obs:
            payload = {
                "model": self.price.model_id,
                "messages": build_natural_messages(
                    obs, self._option_order, self.prompt_version, self._order_seed
                ),
                "max_tokens": max_output(self.prompt_version),
                "response_format": {"type": "json_object"},
                "stream": False,
            }
            if self.price.reasoning_can_be_off:
                payload["reasoning_effort"] = "none"
            self._final = obs, json.dumps(payload, ensure_ascii=False).encode()
        return self._final[1]

    def limits(self, obs: NaturalObservation) -> TokenLimits:
        return TokenLimits(
            max_input_tokens=len(self.body(obs)) + TEMPLATE_OVERHEAD_TOKENS, max_output_tokens=max_output(self.prompt_version)
        )

    def trace(self, obs: NaturalObservation, delivery: str) -> ContextTrace:
        body = self.body(obs)
        return ContextTrace(
            prompt_version=self.prompt_version,
            adapter_version=self.adapter_version,
            body_sha256=hashlib.sha256(body).hexdigest(),
            body_bytes=len(body),
            items_loaded=carried_ids(body),
            delivery=delivery,
            options=None
            if RULES_OF_PROMPT[self.prompt_version] == "natural-1"
            else option_list(self._option_order, self._order_seed, obs, self.prompt_version),
        )


class NaturalTransport(_NaturalBody):
    source = "api"

    def __init__(
        self,
        client: CosmosinClient | None,
        price: PriceVersion,
        option_order: str = "baku",
        prompt_version: str = NATURAL_PROMPT,
        seed: int = 0,
    ):
        super().__init__(price, option_order, prompt_version, seed)
        self.client = client

    def send(self, attempt_id: str, obs: NaturalObservation) -> Reply:
        key = request_key(attempt_id)
        headers = {"Idempotency-Key": key, "x-request-id": key}
        reply = interpret(self.client.request("POST", "/v1/chat/completions", self.body(obs), headers))
        if reply.model_version and reply.model_version != self.price.model_id:
            return reply.model_copy(update={"halt": "model_version_changed", "outcome": "unknown", "decision": None})
        return reply


class NaturalFixtureTransport(_NaturalBody):
    source = "fixture"
    adapter_version = FIXTURE_ADAPTER

    def __init__(
        self,
        fixture: NaturalFixture,
        seed: int,
        share_ae: int,
        option_order: str = "baku",
        prompt_version: str = NATURAL_PROMPT,
    ):
        super().__init__(NATURAL_FIXTURE_PRICE, option_order, prompt_version, seed)
        self._fixture = fixture
        self._answers = {(a.agent_id, a.day): a for a in fixture.answers}
        self._seed = seed
        self._share_ae = share_ae

    def _answer(self, obs: NaturalObservation) -> NaturalAnswer:
        fixed = self._answers.get((obs.agent_id, obs.day))
        if fixed:
            return fixed
        decision = invent(self._fixture.generator, obs, self._seed)
        return NaturalAnswer(day=obs.day, agent_id=obs.agent_id, decision=decision)

    def blocks(self, obs: NaturalObservation) -> bool:
        return self._answer(obs).outcome == "local_block"

    def limits(self, obs: NaturalObservation) -> TokenLimits:
        found = super().limits(obs)
        if self._answer(obs).outcome != "budget_denied":
            return found
        beyond = int(Decimal(self._share_ae + 1) / self.price.input_per_mtok)
        return found.model_copy(update={"max_input_tokens": max(found.max_input_tokens, beyond)})

    def send(self, attempt_id: str, obs: NaturalObservation) -> Reply:
        answer = self._answer(obs)
        if not answer.sent:
            raise NotSent
        if answer.outcome == "unavailable":
            raise DeliveryTimeout
        text = answer.decision if isinstance(answer.decision, str) else json.dumps(answer.decision, ensure_ascii=False)
        used = answer.usage or Usage(input_tokens=len(self.body(obs)) // 4, output_tokens=max(1, len(text) // 4))
        if answer.outcome == "rate_limited":
            used = Usage()
        return Reply(outcome=answer.outcome, decision=text, usage=used, bill_id=f"contoh-{attempt_id}")
