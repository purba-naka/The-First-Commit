from decimal import Decimal

import pytest

from first_commit.models import TokenLimits, Usage
from first_commit.pricing import PriceError, actual_cost_ae, load_catalog, max_cost_ae
from first_commit.providers.fixture import FIXTURE_LIMITS, FIXTURE_PRICE

LIMITS = TokenLimits(max_input_tokens=1000, max_output_tokens=250)


def test_fixture_price_matches_the_examples_in_the_plan():
    assert max_cost_ae(FIXTURE_PRICE, FIXTURE_LIMITS) == 500
    assert actual_cost_ae(FIXTURE_PRICE, Usage(input_tokens=650, output_tokens=200)) == 385
    assert actual_cost_ae(FIXTURE_PRICE, Usage(input_tokens=800)) == 80


def test_reservation_ignores_cache_discount_and_rounds_up():
    luna = load_catalog()["gpt-6-luna"]
    assert max_cost_ae(luna, LIMITS) == 60
    assert max_cost_ae(luna, TokenLimits(max_input_tokens=1, max_output_tokens=1)) == 1
    cached = Usage(cached_input_tokens=1000, output_tokens=250)
    assert actual_cost_ae(luna, cached) == 29


def test_cost_formula_matches_the_cosmosin_documentation():
    price = load_catalog()["deepseek-v4-flash"].model_copy(
        update={
            "input_per_mtok": Decimal("0.164"),
            "cached_input_per_mtok": Decimal("0.041"),
            "output_per_mtok": Decimal("0.491"),
        }
    )
    assert actual_cost_ae(price, Usage(input_tokens=2000, cached_input_tokens=6000, output_tokens=2000)) == 1556
    assert actual_cost_ae(price, Usage(input_tokens=1)) == 1


def test_catalog_marks_capacity_and_removed_refusals():
    catalog = load_catalog().values()
    assert all(p.zero_retention == (p.capacity == "partner") for p in catalog)
    assert all(p.capacity == "aggregated" for p in catalog if p.model_id.endswith(":eco") or p.lab == "OpenAI")
    assert {p.model_id for p in catalog if p.refusals_removed} == {
        p.model_id for p in catalog if "abliterated" in p.model_id
    }


def test_every_catalog_price_bounds_any_usage_within_limits():
    catalog = load_catalog()
    assert {p.provider_id for p in catalog.values()} == {"cosmosin"}
    assert len(catalog) == 30
    for price in catalog.values():
        cap = max_cost_ae(price, LIMITS)
        for kind in ("input_tokens", "cached_input_tokens", "cache_write_tokens"):
            assert actual_cost_ae(price, Usage(**{kind: 1000, "output_tokens": 250})) <= cap


@pytest.mark.parametrize(
    ("change", "limits"),
    [
        ({"output_per_mtok": None}, LIMITS),
        ({"input_per_mtok": None}, LIMITS),
        ({"output_cap_covers_reasoning": False}, LIMITS),
        ({"tier_max_input_tokens": 999}, LIMITS),
        ({"max_output_tokens": 249}, LIMITS),
    ],
)
def test_unbounded_or_unknown_prices_are_rejected(change, limits):
    with pytest.raises(PriceError):
        max_cost_ae(FIXTURE_PRICE.model_copy(update=change), limits)


def test_fixed_cost_is_part_of_the_reservation():
    price = FIXTURE_PRICE.model_copy(update={"fixed_per_call_usd": Decimal("0.0001")})
    assert max_cost_ae(price, FIXTURE_LIMITS) == 600
