from __future__ import annotations

import hashlib
import http.client
import json
import time
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from pydantic import SecretStr

from ..models import ContextTrace, Observation, Scenario, TokenLimits, Usage
from ..netguard import online
from ..pricing import PriceVersion
from ..prompts import PORTRAIT_PROMPT, PROMPT_VERSION, build_messages, build_portrait_messages
from . import DeliveryTimeout, NotSent, Reply

ADAPTER_VERSION = "cosmosin-1"
MAX_OUTPUT_TOKENS = 400
TEMPLATE_OVERHEAD_TOKENS = 256
MAX_BODY_BYTES = 1_000_000
MAX_PATIENCE_SECONDS = 60

FILTER_CODES = frozenset({"content_blocked", "content_policy_violation"})
RATE_CODES = frozenset(
    {"rate_limit_exceeded", "user_rpm_limit", "user_tpm_limit", "user_concurrent_limit", "model_rate_limited"}
)
DOWN_CODES = frozenset(
    {"server_error", "model_unavailable", "request_timeout", "model_capacity_exhausted", "service_unavailable"}
)
HALT_CODES = frozenset(
    {
        "missing_api_key",
        "invalid_api_key",
        "expired_api_key",
        "insufficient_balance",
        "account_suspended",
        "account_closed",
        "account_frozen",
        "management_key_not_allowed",
        "key_disabled_by_admin",
        "key_spend_limit",
        "model_not_found",
        "invalid_json",
        "invalid_parameter",
        "missing_required_parameter",
        "context_length_exceeded",
        "request_too_large",
    }
)


@dataclass(frozen=True)
class HttpReply:
    status: int
    request_id: str | None
    body: bytes

    def json(self) -> Any:
        try:
            return json.loads(self.body, parse_float=Decimal)
        except ValueError:
            return None


def _https(timeout: float) -> http.client.HTTPConnection:
    return http.client.HTTPSConnection("api.cosmosin.io", timeout=timeout)


class CosmosinClient:
    def __init__(
        self,
        api_key: SecretStr | None,
        connect: Callable[[float], http.client.HTTPConnection] = _https,
        connect_timeout: float = 10,
        deadline: float = 90,
        post_interval: float = 1.1,
    ):
        self._api_key = api_key
        self._connect = connect
        self._connect_timeout = connect_timeout
        self._deadline = deadline
        self._post_interval = post_interval
        self._next_post = 0.0

    def _respect(self, retry_after: str | None) -> None:
        if retry_after and retry_after.strip().isdecimal():
            self._next_post = max(self._next_post, time.monotonic() + int(retry_after))

    def request(
        self, method: str, path: str, body: bytes | None = None, headers: dict[str, str] | None = None
    ) -> HttpReply:
        sent = {"Accept": "application/json", "User-Agent": "first-commit", **(headers or {})}
        if self._api_key is not None:
            sent["Authorization"] = f"Bearer {self._api_key.get_secret_value()}"
        if body is not None:
            sent["Content-Type"] = "application/json"
        if method == "POST":
            wait = self._next_post - time.monotonic()
            if wait > MAX_PATIENCE_SECONDS:
                raise NotSent
            time.sleep(max(0.0, wait))
            self._next_post = time.monotonic() + self._post_interval
        connection = self._connect(self._connect_timeout)
        request_id = None
        with online():
            try:
                connection.connect()
            except OSError:
                connection.close()
                raise NotSent from None
            ends = time.monotonic() + self._deadline
            sock = connection.sock
            try:
                sock.settimeout(self._deadline)
                connection.request(method, path, body=body, headers=sent)
                response = connection.getresponse()
                request_id = response.getheader("x-request-id")
                self._respect(response.getheader("Retry-After"))
                chunks, size = [], 0
                while not response.isclosed():
                    remaining = ends - time.monotonic()
                    if remaining <= 0 or size > MAX_BODY_BYTES:
                        raise TimeoutError
                    sock.settimeout(remaining)
                    chunk = response.read1(65_536)
                    if not chunk:
                        break
                    chunks.append(chunk)
                    size += len(chunk)
                if response.length:
                    raise http.client.IncompleteRead(b"")
                return HttpReply(response.status, request_id, b"".join(chunks))
            except (OSError, http.client.HTTPException):
                raise DeliveryTimeout(request_id) from None
            finally:
                connection.close()


def _count(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError
    return value


def parse_usage(body: Any) -> tuple[Usage | None, Decimal | None]:
    try:
        raw = body["usage"]
        prompt = _count(raw["prompt_tokens"])
        cached = _count((raw.get("prompt_tokens_details") or {}).get("cached_tokens") or 0)
        output = _count(raw["completion_tokens"])
        reasoning = _count((raw.get("completion_tokens_details") or {}).get("reasoning_tokens") or 0)
        if cached > prompt:
            raise ValueError
    except (KeyError, TypeError, ValueError, AttributeError):
        return None, None
    usage = Usage(
        input_tokens=prompt - cached, cached_input_tokens=cached, output_tokens=output, reasoning_tokens=reasoning
    )
    return usage, _reported_cost(raw)


def _reported_cost(raw: Any) -> Decimal | None:
    cost = raw.get("cost") if isinstance(raw, dict) else None
    known = isinstance(cost, (int, Decimal)) and not isinstance(cost, bool) and cost >= 0
    return Decimal(cost) if known else None


def _billing(body: dict[str, Any], documented_free: bool) -> tuple[Usage | None, Decimal | None, str]:
    raw = body.get("usage")
    usage, cost = parse_usage(body)
    if usage is not None:
        return usage, cost, "metering"
    if raw is None and documented_free:
        return Usage(), None, "kontrak_error_gratis"
    if raw is None:
        return None, None, "tanpa_metering"
    reported = _reported_cost(raw)
    return None, None, f"metering_tidak_lengkap, biaya dilaporkan {'tidak ada' if reported is None else f'${reported}'}"


def _from_error(code: Any, usage: Usage | None) -> Reply | None:
    if code in FILTER_CODES:
        return Reply(outcome="filtered", reason=code, usage=usage)
    if code in RATE_CODES:
        return Reply(outcome="rate_limited", reason=code, usage=usage)
    if code in DOWN_CODES:
        return Reply(outcome="unavailable", reason=code, usage=usage)
    if code in HALT_CODES:
        return Reply(outcome="unavailable", reason=code, usage=usage, halt=code)
    return None


def interpret(http_reply: HttpReply) -> Reply:
    body = http_reply.json()
    known = body if isinstance(body, dict) else {}
    error = known.get("error")
    code = error.get("code") if isinstance(error, dict) else None
    failed = http_reply.status != 200 or error is not None
    documented_free = http_reply.status != 200 and code in FILTER_CODES | RATE_CODES | DOWN_CODES | HALT_CODES
    usage, cost, basis = _billing(known, documented_free)
    if http_reply.status != 200:
        reply = _from_error(code, usage) or Reply(
            outcome="unknown", reason=f"http_{http_reply.status}", usage=usage
        )
    elif error is not None:
        reply = _from_error(code, usage) or Reply(outcome="unknown", reason="error_tidak_dikenal", usage=usage)
    else:
        reply = _from_choice(known, usage)
    version = known.get("model")
    return reply.model_copy(
        update={
            "reported_usd": cost,
            "failed": failed,
            "billing_basis": basis,
            "model_version": version if isinstance(version, str) else None,
            "bill_id": http_reply.request_id,
            "provider_request_id": http_reply.request_id,
        }
    )


def _from_choice(body: dict[str, Any], usage: Usage | None) -> Reply:
    try:
        choice = body["choices"][0]
        message, finish = choice["message"], choice["finish_reason"]
        refusal, content = message.get("refusal"), message.get("content")
    except (KeyError, IndexError, TypeError, AttributeError):
        return Reply(outcome="unknown", reason="bentuk_respons_asing", usage=usage)
    if finish == "content_filter":
        return Reply(outcome="filtered", reason=finish, usage=usage)
    if refusal:
        return Reply(outcome="refused", reason="refusal", usage=usage)
    if finish == "length":
        return Reply(outcome="invalid", reason="terpotong", usage=usage)
    if finish != "stop":
        return Reply(outcome="unknown", reason="finish_reason_asing", usage=usage)
    if not isinstance(content, str) or not content.strip():
        return Reply(outcome="invalid", reason="isi_kosong", usage=usage)
    return Reply(outcome="ok", decision=content, usage=usage)


def request_key(attempt_id: str) -> str:
    return "fc-" + hashlib.sha256(attempt_id.encode()).hexdigest()[:40]


class CosmosinTransport:
    source = "api"

    def __init__(
        self,
        client: CosmosinClient,
        price: PriceVersion,
        scenario: Scenario,
        agents: list[str] | None,
        prompt_version: str = PROMPT_VERSION,
        strategy: str | None = None,
    ):
        self.client = client
        self.price = price
        self._scenario = scenario
        self._agents = None if agents is None else frozenset(agents)
        self.prompt_version = prompt_version
        self._strategy = strategy
        self._final: tuple[Observation, bytes] | None = None

    def handles(self, obs: Observation) -> bool:
        return self._agents is None or obs.agent_id in self._agents

    def blocks(self, obs: Observation) -> bool:
        return False

    def messages(self, obs: Observation) -> list[dict[str, str]]:
        return build_messages(obs, self._scenario, self.prompt_version, self._strategy)

    def body(self, obs: Observation) -> bytes:
        if self._final is None or self._final[0] is not obs:
            self._final = obs, self._build(obs)
        return self._final[1]

    def trace(self, obs: Observation, delivery: str) -> ContextTrace:
        body = self.body(obs)
        data = json.loads(json.loads(body)["messages"][-1]["content"])
        waiting, loaded = list(obs.memories), []
        for text in data.get("memories", []):
            found = next((m for m in waiting if m.text == text), None)
            if found:
                waiting.remove(found)
                loaded.append(found.memory_id)
        written = (data.get("who_you_are") or {}).get("identity") or data.get("current_identity")
        return ContextTrace(
            prompt_version=self.prompt_version,
            adapter_version=ADAPTER_VERSION,
            body_sha256=hashlib.sha256(body).hexdigest(),
            body_bytes=len(body),
            memories_loaded=loaded,
            identity_loaded=written is not None,
            delivery=delivery,
        )

    def _build(self, obs: Observation) -> bytes:
        payload = {
            "model": self.price.model_id,
            "messages": self.messages(obs),
            "max_tokens": MAX_OUTPUT_TOKENS,
            "response_format": {"type": "json_object"},
            "stream": False,
        }
        if self.price.reasoning_can_be_off:
            payload["reasoning_effort"] = "none"
        return json.dumps(payload, ensure_ascii=False).encode()

    def limits(self, obs: Observation) -> TokenLimits:
        return TokenLimits(
            max_input_tokens=len(self.body(obs)) + TEMPLATE_OVERHEAD_TOKENS, max_output_tokens=MAX_OUTPUT_TOKENS
        )

    def send(self, attempt_id: str, obs: Observation) -> Reply:
        key = request_key(attempt_id)
        headers = {"Idempotency-Key": key, "x-request-id": key}
        return interpret(self.client.request("POST", "/v1/chat/completions", self.body(obs), headers))


class PortraitWriter(CosmosinTransport):
    def __init__(self, client: CosmosinClient, price: PriceVersion, scenario: Scenario, agents: list[str] | None):
        super().__init__(client, price, scenario, agents, PORTRAIT_PROMPT)

    def messages(self, obs: Observation) -> list[dict[str, str]]:
        return build_portrait_messages(obs)
