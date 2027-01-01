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
from .pricing import PriceVersion, known_prices, load_catalog
from .prompts import PROMPT_VERSIONS, PromptUnfit, check_prompt, check_routes, needed_features
from .providers import DeliveryTimeout, NotSent
from .providers.cosmosin import (
    ADAPTER_VERSION,
    CosmosinClient,
    CosmosinTransport,
    PortraitWriter,
    parse_usage,
    request_key,
)
from .providers.natural import FIXTURE_ADAPTER, NATURAL_FIXTURE_PRICE, NaturalTransport, natural_sampling
from .providers.pupuk import PUPUK, PUPUK_ADAPTER, PupukClient, PupukTransport
from .guard import describe, unrecorded
from .routing import RULE, RoutedProvider
from .senate import energy_shares
from .settings import Settings
from .worlds import NATURAL
from .worlds.natural import quota
from .worlds.natural_prompt import NATURAL_PROMPT, NATURAL_PROMPTS, RULES_OF_PROMPT, SAVINGS_PROMPTS
from .worlds.natural_types import BEINGS, NaturalManifest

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
    runs_dir: Path | None = None

    @classmethod
    def from_settings(cls, settings: Settings) -> LiveAccess:
        if settings.uses_pupuk and settings.pupuk_url:
            return cls(settings, PupukClient(settings.pupuk_key, settings.pupuk_url))
        return cls(settings, CosmosinClient(settings.api_key))


def _is_pupuk(client: Any) -> bool:
    return getattr(client, "provider_id", None) == PUPUK


def _get(client: CosmosinClient, path: str) -> Any:
    try:
        reply = client.request("GET", path)
    except (NotSent, DeliveryTimeout):
        raise LiveNotReady(f"{'Pupuk' if _is_pupuk(client) else 'CosmosIn'} tidak dapat dihubungi") from None
    body = reply.json()
    if reply.status != 200 or not isinstance(body, dict):
        error = body.get("error") if isinstance(body, dict) else None
        code = error.get("code") if isinstance(error, dict) else None
        raise LiveNotReady(f"{'Pupuk' if _is_pupuk(client) else 'CosmosIn'} menjawab HTTP {reply.status} {code or ''}".strip())
    return body.get("data")


def verify_price(client: CosmosinClient, price: PriceVersion) -> None:
    if _is_pupuk(client) != (price.provider_id == PUPUK):
        raise LiveNotReady(f"{price.model_id} bukan model penyedia yang dipilih")
    listed = next((m for m in _get(client, "/v1/models") or [] if m.get("id") == price.model_id), None)
    if listed is None:
        raise LiveNotReady(f"{price.model_id} tidak lagi dijual di {'Pupuk' if _is_pupuk(client) else 'CosmosIn'}")
    if _is_pupuk(client):
        return
    now = listed["pricing"]
    current = tuple(
        Decimal(str(now[name]))
        for name in ("per_1m_input_tokens", "per_1m_cache_read_tokens", "per_1m_output_tokens")
    )
    known = (price.input_per_mtok, price.cached_input_per_mtok, price.output_per_mtok)
    if current != known:
        raise LiveNotReady(f"harga {price.model_id} berubah dari {known} menjadi {current}, perbarui katalog")


def account(client: CosmosinClient) -> dict[str, Any]:
    if _is_pupuk(client):
        raise LiveNotReady("Pupuk tidak menyediakan saldo atau batas belanja lewat API")
    key, credits = _get(client, "/v1/key"), _get(client, "/v1/credits")
    return {"balance_usd": credits["balance"], "spend_limit": key["spend_limit"], "key_type": key["type"]}


def _ae(usd: Decimal) -> int:
    return int(usd * 1_000_000)


def billing_gaps(ledger_path: Path, runs_dir: Path | None = None) -> str | None:
    found = unrecorded({ledger_path.parent.parent / "runs", runs_dir} - {None}, ledger_path)
    return describe(found) if found else None


def ensure_live_cycle(access: LiveAccess, ledger: Ledger, clock: Clock) -> str:
    if gap := billing_gaps(access.ledger_path, access.runs_dir):
        raise LiveNotReady(gap)
    cap = _ae(access.settings.cycle_cap_usd)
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
    return cycle_id


def _candidate(name: str) -> tuple[PriceVersion, str]:
    model_id, _, prompt = name.partition("@")
    price = load_catalog().get(model_id)
    if price is None or prompt not in PROMPT_VERSIONS:
        raise LiveNotReady(f"rute {name} tidak dikenal")
    return price, prompt


@dataclass(frozen=True)
class EnergySplit:
    run_cap_ae: int
    shares: dict[str, int]
    premium_ae: int

    @property
    def shared_ae(self) -> int:
        return sum(self.shares.values())

    @property
    def unshared_ae(self) -> int:
        return self.run_cap_ae - self.shared_ae


def split_energy(manifest: RunManifest, run_cap_ae: int) -> EnergySplit:
    config, premium = manifest.config, len(manifest.config.grants)
    if not config.genesis:
        share = run_cap_ae // (len(config.api_agents) + premium)
        return EnergySplit(run_cap_ae, dict.fromkeys(config.api_agents, share), share if premium else 0)
    if config.energy_ae > run_cap_ae:
        raise LiveNotReady(
            f"dunia membagikan {config.energy_ae} Æ, tetapi batas run hanya {run_cap_ae} Æ. "
            "Kecilkan --energy-ae atau naikkan FIRST_COMMIT_RUN_CAP_USD"
        )
    split = EnergySplit(run_cap_ae, energy_shares(config, [h.agent_id for h in manifest.scenario.households]), 0)
    if premium and split.unshared_ae < premium:
        raise LiveNotReady("tidak ada sisa batas run untuk hak model premium")
    return EnergySplit(run_cap_ae, split.shares, split.unshared_ae // premium if premium else 0)


def open_live_gateway(access: Any, manifest: RunManifest, clock: Clock) -> Any:
    if access is None:
        raise LiveNotReady("run live hanya dapat dilanjutkan lewat akses live")
    if remote := getattr(access, "open_run", None):
        return remote(manifest)
    if manifest.world_kind == NATURAL:
        return _open_natural_gateway(access, manifest, clock)
    settings = access.settings
    missing = settings.missing_for_live()
    if missing:
        raise LiveNotReady(f"mode live belum siap: {', '.join(missing)}")
    config = manifest.config
    price = settings.price
    if price.provider_id == PUPUK:
        raise LiveNotReady("Pupuk hanya tersedia untuk dunia natural")
    if price.model_id != config.model_id:
        raise LiveNotReady(f"run ini memakai {config.model_id}, .env memilih {price.model_id}")
    if not config.api_agents:
        raise LiveNotReady("mode live butuh minimal satu rumah tangga yang memakai API")
    if config.hiring:
        raise LiveNotReady("jasa konsultan belum tersedia di mode live")
    if config.senate:
        raise LiveNotReady("pemerintahan belum tersedia di mode live")
    if config.speech:
        raise LiveNotReady("bahasa warga belum tersedia di mode live")
    if config.sun or config.token_price_percent != 100:
        raise LiveNotReady("jatah energi harian dan harga buatan hanya untuk contoh")
    founders = {h.agent_id for h in manifest.scenario.households}
    if strangers := sorted(set(config.api_agents) - founders):
        raise LiveNotReady(f"izin API untuk {', '.join(strangers)} tidak sah, bukan warga awal")
    split = split_energy(manifest, _ae(settings.run_cap_usd))
    if manifest.prompt_version not in PROMPT_VERSIONS:
        raise LiveNotReady(f"prompt {manifest.prompt_version} tidak dikenal")
    try:
        check_prompt(manifest.prompt_version, needed_features(config))
        check_routes(config)
    except PromptUnfit as error:
        raise LiveNotReady(str(error)) from None
    routes = {c: _candidate(name) for c, name in config.routes.items() if name != RULE}
    premium, revoked = {}, {}
    for c, grant in config.grants.items():
        known, prompt = _candidate(grant.candidate)
        now = f"{known.pricing_version}+{prompt}"
        if grant.version == now:
            premium[c] = known, prompt
        else:
            revoked[c] = f"{grant.candidate} dibuktikan pada {grant.version or 'versi tak tercatat'}, sekarang {now}"
    used = {p.model_id: p for p, _ in [*routes.values(), *premium.values()]} if config.routes else {price.model_id: price}
    for each in used.values():
        verify_price(access.client, each)

    ledger = Ledger(access.ledger_path, "live", clock)
    try:
        if problems := ledger.audit():
            raise LiveNotReady(f"ledger tidak konsisten, jalankan offline dulu: {'; '.join(problems[:3])}")
        run_cap = _ae(settings.run_cap_usd)
        cycle_id = ensure_live_cycle(access, ledger, clock)
        world, run = manifest.world_id, manifest.run_id
        if config.genesis and ledger.funded_elsewhere(world, cycle_id):
            raise LiveNotReady("dunia dengan kelahiran tidak bisa menyeberang siklus biaya, lanjutkan sebagai cabang offline")
        ledger.allocate(cycle_id, "world", world, run_cap)
        ledger.allocate(cycle_id, "run", run, run_cap, parent=world, max_calls=settings.run_cap_calls)
        for agent_id, share in split.shares.items():
            ledger.allocate(cycle_id, "agent", f"{world}/{agent_id}", share, parent=world)

        def gateway(priced: PriceVersion, prompt: str, owner: str | None = None, label: str = "a1") -> Gateway:
            transport = CosmosinTransport(
                access.client, priced, manifest.scenario, config.api_agents, prompt, config.strategy
            )
            return Gateway(transport, ledger, manifest, access.pool, owner, label)

        if not config.routes:
            return gateway(price, manifest.prompt_version)
        for category, reason in revoked.items():
            ledger.revoke(f"{world}/hak-{category}", reason)
        premium = {c: candidate for c, candidate in premium.items() if not ledger.revoked(f"{world}/hak-{c}")}
        for category, grant in config.grants.items():
            owner = f"{world}/hak-{category}"
            ledger.allocate(cycle_id, "agent", owner, split.premium_ae, parent=world, max_calls=grant.uses)
        defaults = {c: gateway(*candidate) for c, candidate in routes.items()}
        granted = {c: gateway(*candidate, f"hak-{c}", "hak") for c, candidate in premium.items()}
        if not defaults and not granted:
            raise LiveNotReady("semua jenis tugas memakai aturan tetap, tidak perlu mode live")
        provider = RoutedProvider(defaults, granted, ledger)
        provider.revoked = {c: reason for c in config.grants if (reason := ledger.revoked(f"{world}/hak-{c}"))}
        return provider
    except BaseException:
        ledger.close()
        raise


def describe_provider(model_id: str | None, prompt_version: str = NATURAL_PROMPT) -> dict[str, Any]:
    if prompt_version not in RULES_OF_PROMPT:
        raise ValueError(f"prompt {prompt_version} tidak dikenal, pilihannya {', '.join(NATURAL_PROMPTS)}")
    if model_id is None:
        price, adapter = NATURAL_FIXTURE_PRICE, FIXTURE_ADAPTER
    else:
        price = known_prices()[model_id]
        adapter = PUPUK_ADAPTER if price.provider_id == PUPUK else ADAPTER_VERSION
    return {
        "prompt_version": prompt_version,
        "adapter_version": adapter,
        "provider_id": price.provider_id,
        "pricing_version": price.pricing_version,
        "sampling": natural_sampling(price, prompt_version),
    }


def natural_mismatch(settings: Settings, manifest: NaturalManifest) -> str | None:
    config = manifest.config
    if settings.model != config.model_id:
        return f"batas eksperimen: dunia ini memakai {config.model_id}, pengaturan memilih {settings.model}"
    if (config.refill == "tabungan") != (manifest.prompt_version in SAVINGS_PROMPTS):
        return "aturan tabungan dan prompt tidak sesuai"
    if manifest.prompt_version not in RULES_OF_PROMPT:
        return f"prompt {manifest.prompt_version} tidak tersedia lagi"
    now = describe_provider(config.model_id, manifest.prompt_version)
    if changed := [name for name, value in now.items() if getattr(manifest, name) != value]:
        return f"batas eksperimen: {', '.join(changed)} berubah sejak dunia dibuat, tidak ada kiriman baru"
    run_cap = _ae(settings.run_cap_usd)
    if config.energy_ae > run_cap:
        return f"dunia membagikan {config.energy_ae} Æ, tetapi batas run hanya {run_cap} Æ"
    return None


def _open_natural_gateway(access: LiveAccess, manifest: NaturalManifest, clock: Clock) -> Gateway:
    settings, config = access.settings, manifest.config
    if missing := settings.missing_for_live():
        raise LiveNotReady(f"mode live belum siap: {', '.join(missing)}")
    if mismatch := natural_mismatch(settings, manifest):
        raise LiveNotReady(mismatch)
    run_cap = _ae(settings.run_cap_usd)
    verify_price(access.client, settings.price)
    ledger = Ledger(access.ledger_path, "live", clock)
    try:
        if problems := ledger.audit():
            raise LiveNotReady(f"ledger tidak konsisten: {'; '.join(problems[:3])}")
        cycle_id, world = ensure_live_cycle(access, ledger, clock), manifest.world_id
        if not config.refill and ledger.funded_elsewhere(world, cycle_id):
            raise LiveNotReady("batas eksperimen: siklus biaya berganti sejak dunia dibuat")
        ledger.allocate(cycle_id, "world", world, run_cap)
        ledger.allocate(cycle_id, "run", manifest.run_id, run_cap, parent=world, max_calls=settings.run_cap_calls)
        if config.refill == "tabungan":
            ledger.recover(manifest.run_id)
            ledger.allocate_savings(cycle_id, world, BEINGS, config.energy_ae)
        else:
            for agent_id in BEINGS:
                ledger.allocate(cycle_id, "agent", f"{world}/{agent_id}", quota(config), parent=world)
        transport = (PupukTransport if _is_pupuk(access.client) else NaturalTransport)(
            access.client, settings.price, config.option_order, manifest.prompt_version, config.seed
        )
        return Gateway(transport, ledger, manifest, access.pool)
    except BaseException:
        ledger.close()
        raise


def open_live_portraits(access: Any, manifest: RunManifest, gateway: Any) -> Any:
    if not manifest.config.portraits:
        return None
    if remote := getattr(gateway, "portraits", None):
        return remote()
    writer = PortraitWriter(access.client, access.settings.price, manifest.scenario, manifest.config.api_agents)
    return Gateway(writer, gateway.ledger, manifest, access.pool, label="jati")


def reconcile(access: LiveAccess, ledger: Ledger, attempt_id: str, request_id: str | None = None) -> int | None:
    if _is_pupuk(access.client):
        return None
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
