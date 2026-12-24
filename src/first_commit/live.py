from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any
from urllib.parse import quote

from .aether import Ledger
from .clock import Clock
from .gateway import Gateway
from .models import RunManifest
from .pricing import PriceVersion
from .providers import DeliveryTimeout, NotSent
from .providers.cosmosin import CosmosinClient, CosmosinTransport, parse_usage, request_key
from .settings import Settings

LIVE_LEDGER = Path("private") / "billing.sqlite"
CYCLE_DAYS = 30
POOLS = (("life", 60), ("research", 25), ("reserve", 15))


class LiveNotReady(ValueError):
    pass


@dataclass(frozen=True)
class LiveAccess:
    settings: Settings
    client: CosmosinClient
    ledger_path: Path = LIVE_LEDGER
    pool: str = "life"

    @classmethod
    def from_settings(cls, settings: Settings) -> LiveAccess:
        return cls(settings, CosmosinClient(settings.api_key))


def _get(client: CosmosinClient, path: str) -> Any:
    try:
        reply = client.request("GET", path)
    except (NotSent, DeliveryTimeout):
        raise LiveNotReady("CosmosIn tidak dapat dihubungi") from None
    body = reply.json()
    if reply.status != 200 or not isinstance(body, dict):
        error = body.get("error") if isinstance(body, dict) else None
        code = error.get("code") if isinstance(error, dict) else None
        raise LiveNotReady(f"CosmosIn menjawab HTTP {reply.status} {code or ''}".strip())
    return body.get("data")


def verify_price(client: CosmosinClient, price: PriceVersion) -> None:
    listed = next((m for m in _get(client, "/v1/models") or [] if m.get("id") == price.model_id), None)
    if listed is None:
        raise LiveNotReady(f"{price.model_id} tidak lagi dijual di CosmosIn")
    now = listed["pricing"]
    current = tuple(
        Decimal(str(now[name]))
        for name in ("per_1m_input_tokens", "per_1m_cache_read_tokens", "per_1m_output_tokens")
    )
    known = (price.input_per_mtok, price.cached_input_per_mtok, price.output_per_mtok)
    if current != known:
        raise LiveNotReady(f"harga {price.model_id} berubah dari {known} menjadi {current}, perbarui katalog")


def account(client: CosmosinClient) -> dict[str, Any]:
    key, credits = _get(client, "/v1/key"), _get(client, "/v1/credits")
    return {"balance_usd": credits["balance"], "spend_limit": key["spend_limit"], "key_type": key["type"]}


def _ae(usd: Decimal) -> int:
    return int(usd * 1_000_000)


def open_live_gateway(access: LiveAccess, manifest: RunManifest, clock: Clock) -> Gateway:
    settings = access.settings
    missing = settings.missing_for_live()
    if missing:
        raise LiveNotReady(f"mode live belum siap: {', '.join(missing)}")
    config = manifest.config
    price = settings.price
    if price.model_id != config.model_id:
        raise LiveNotReady(f"run ini memakai {config.model_id}, .env memilih {price.model_id}")
    if not config.api_agents:
        raise LiveNotReady("mode live butuh minimal satu rumah tangga yang memakai API")
    verify_price(access.client, price)

    ledger = Ledger(access.ledger_path, "live", clock)
    try:
        cap, run_cap = _ae(settings.cycle_cap_usd), _ae(settings.run_cap_usd)
        cycle = ledger.current_cycle()
        if cycle is None:
            cycle_id = f"{clock.utcnow():%Y-%m-%d}"
            ledger.open_cycle(cycle_id, clock.utcnow(), CYCLE_DAYS, cap)
        elif cycle["cap_ae"] != cap:
            raise LiveNotReady(f"siklus {cycle['cycle_id']} memakai batas {cycle['cap_ae']} Æ, .env meminta {cap} Æ")
        else:
            cycle_id = cycle["cycle_id"]
        for pool, percent in POOLS:
            share = cap * percent // 100
            daily = share // CYCLE_DAYS if pool == "life" else None
            ledger.allocate(cycle_id, "pool", pool, share, daily_release_ae=daily)
        world, run = manifest.world_id, manifest.run_id
        ledger.allocate(cycle_id, "world", world, run_cap)
        ledger.allocate(cycle_id, "run", run, run_cap, parent=world, max_calls=settings.run_cap_calls)
        for agent_id in config.api_agents:
            ledger.allocate(
                cycle_id, "agent", f"{world}/{agent_id}", run_cap // len(config.api_agents), parent=world
            )
        transport = CosmosinTransport(access.client, price, manifest.scenario, config.api_agents)
        return Gateway(transport, ledger, manifest, access.pool)
    except BaseException:
        ledger.close()
        raise


def reconcile(access: LiveAccess, ledger: Ledger, attempt_id: str, request_id: str | None = None) -> int | None:
    lookup = request_id or request_key(attempt_id)
    reply = access.client.request("GET", f"/v1/generation?id={quote(lookup, safe='')}")
    if reply.status == 404:
        return None
    body = reply.json()
    data = body.get("data") if isinstance(body, dict) else None
    if reply.status != 200 or not isinstance(data, dict):
        raise LiveNotReady(f"rekonsiliasi gagal, HTTP {reply.status}")
    if data.get("final_state") is None:
        return None
    usage, cost = parse_usage(
        {
            "usage": {
                "prompt_tokens": data.get("tokens_prompt"),
                "prompt_tokens_details": {"cached_tokens": data.get("tokens_cached")},
                "completion_tokens": data.get("tokens_completion"),
                "cost": data.get("total_cost"),
            }
        }
    )
    if usage is None or cost is None:
        return None
    return ledger.settle(attempt_id, usage, data.get("request_id"), cost)
