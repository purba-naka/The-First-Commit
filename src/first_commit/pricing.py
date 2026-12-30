from __future__ import annotations

from datetime import date
from decimal import ROUND_CEILING, Decimal
from importlib import resources
from typing import Literal

from pydantic import Field, TypeAdapter

from .models import Strict, TokenLimits, Usage


class PriceError(ValueError):
    pass


class PriceVersion(Strict):
    pricing_version: str
    provider_id: str
    model_id: str
    label: str
    lab: str | None = None
    input_per_mtok: Decimal | None = Field(ge=0)
    cached_input_per_mtok: Decimal = Field(ge=0)
    cache_write_per_mtok: Decimal = Field(ge=0)
    output_per_mtok: Decimal | None = Field(ge=0)
    fixed_per_call_usd: Decimal = Field(default=Decimal(0), ge=0)
    tier_max_input_tokens: int | None = None
    max_output_tokens: int
    output_cap_covers_reasoning: bool
    reasoning_can_be_off: bool | None
    capacity: Literal["partner", "aggregated"] | None = None
    zero_retention: bool = False
    refusals_removed: bool = False
    verified_on: date
    source_url: str
    note: str | None = None


_CATALOG = TypeAdapter(list[PriceVersion])


def _read_catalog(name: str) -> dict[str, PriceVersion]:
    text = resources.files(__package__).joinpath(name).read_text(encoding="utf-8")
    return {price.model_id: price for price in _CATALOG.validate_json(text)}


def load_catalog() -> dict[str, PriceVersion]:
    return _read_catalog("pricing_catalog.json")


def known_prices() -> dict[str, PriceVersion]:
    """Katalog CosmosIn ditambah model Pupuk. Pupuk hanya dipakai dunia natural."""
    return {**load_catalog(), **_read_catalog("pricing_pupuk.json")}


def scaled(price: PriceVersion, percent: int) -> PriceVersion:
    rates = ("input_per_mtok", "cached_input_per_mtok", "cache_write_per_mtok", "output_per_mtok")
    changed = {name: getattr(price, name) * percent / 100 for name in rates}
    return price.model_copy(update={"pricing_version": f"{price.pricing_version}-x{percent}", **changed})


def _to_ae(tokens_cost: Decimal, fixed_usd: Decimal) -> int:
    return int((tokens_cost + fixed_usd * 1_000_000).to_integral_value(ROUND_CEILING))


def usd_to_ae(usd: Decimal) -> int:
    return _to_ae(Decimal(0), usd)


def _rates(price: PriceVersion) -> tuple[Decimal, Decimal]:
    if price.input_per_mtok is None or price.output_per_mtok is None:
        raise PriceError(f"harga {price.model_id} tidak lengkap")
    return price.input_per_mtok, price.output_per_mtok


def max_cost_ae(price: PriceVersion, limits: TokenLimits) -> int:
    base, output = _rates(price)
    if not price.output_cap_covers_reasoning:
        raise PriceError(f"reasoning {price.model_id} tidak dibatasi oleh batas keluaran")
    if price.tier_max_input_tokens is not None and limits.max_input_tokens > price.tier_max_input_tokens:
        raise PriceError(f"masukan melewati tingkat harga {price.model_id}")
    if limits.max_output_tokens > price.max_output_tokens:
        raise PriceError(f"keluaran melewati batas {price.model_id}")
    ceiling = max(base, price.cached_input_per_mtok, price.cache_write_per_mtok)
    return _to_ae(limits.max_input_tokens * ceiling + limits.max_output_tokens * output, price.fixed_per_call_usd)


def consistent_cost(price: PriceVersion, usage: Usage, reported_usd: Decimal | None) -> bool:
    return reported_usd is None or usd_to_ae(reported_usd) == actual_cost_ae(price, usage)


def actual_cost_ae(price: PriceVersion, usage: Usage) -> int:
    base, output = _rates(price)
    cost = (
        usage.input_tokens * base
        + usage.cached_input_tokens * price.cached_input_per_mtok
        + usage.cache_write_tokens * price.cache_write_per_mtok
        + usage.output_tokens * output
    )
    return _to_ae(cost, price.fixed_per_call_usd)
