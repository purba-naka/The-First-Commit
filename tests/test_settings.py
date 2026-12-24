import os
import re
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from first_commit.pricing import load_catalog
from first_commit.settings import load_settings

SECRET = "sk-cos-rahasia-sekali-123"


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in list(os.environ):
        if name.startswith("FIRST_COMMIT_"):
            monkeypatch.delenv(name)


def write_env(tmp_path, text):
    path = tmp_path / ".env"
    path.write_text(text, encoding="utf-8")
    return path


def test_defaults_are_offline(tmp_path):
    settings = load_settings(tmp_path / ".env")
    assert settings.live is False
    assert settings.missing_for_live() == [
        "FIRST_COMMIT_MODEL",
        "FIRST_COMMIT_COSMOSIN_API_KEY",
        "FIRST_COMMIT_CYCLE_CAP_USD",
        "FIRST_COMMIT_LIVE=on",
    ]


def test_example_file_parses_to_a_safe_default():
    settings = load_settings(Path(__file__).parents[1] / ".env.example")
    assert (settings.model, settings.live, settings.api_key) == (None, False, None)
    assert (settings.run_cap_usd, settings.run_cap_calls) == (Decimal("0.05"), 5)


def test_complete_settings_and_masked_key(tmp_path):
    path = write_env(
        tmp_path,
        "# catatan\nFIRST_COMMIT_MODEL=gpt-6-luna  # murah\n"
        f'FIRST_COMMIT_COSMOSIN_API_KEY="{SECRET}"\nFIRST_COMMIT_CYCLE_CAP_USD=10\nFIRST_COMMIT_LIVE=on\n',
    )
    settings = load_settings(path)
    assert settings.price.lab == "OpenAI"
    assert settings.missing_for_live() == []
    assert settings.api_key.get_secret_value() == SECRET
    assert SECRET not in repr(settings) + str(settings) + settings.model_dump_json()


def test_example_file_lists_exactly_the_catalog_with_current_prices():
    text = (Path(__file__).parents[1] / ".env.example").read_text(encoding="utf-8")
    listed = re.findall(r"^#\s{6}(\S+)\s+([\d.]+)\s*/\s*([\d.]+)", text, re.M)
    prices = {m: (Decimal(i), Decimal(o)) for m, i, o in listed}
    assert prices == {p.model_id: (p.input_per_mtok, p.output_per_mtok) for p in load_catalog().values()}


@pytest.mark.parametrize(
    "line",
    [
        "FIRST_COMMIT_MODEL=gpt-asal",
        "FIRST_COMMIT_CYCLE_CAP_USD=-1",
        "FIRST_COMMIT_LIVE=entah",
        "FIRST_COMMIT_COSMOSIN_API_KEY=sk-proj-milik-provider-lain",
    ],
)
def test_invalid_values_fail_without_echoing_them(tmp_path, line):
    path = write_env(tmp_path, line)
    with pytest.raises(ValidationError) as error:
        load_settings(path)
    assert line.split("=")[1] not in str(error.value)


def test_environment_overrides_the_file(tmp_path, monkeypatch):
    path = write_env(tmp_path, "FIRST_COMMIT_MODEL=gpt-6-luna\n")
    monkeypatch.setenv("FIRST_COMMIT_MODEL", "deepseek-v4-flash")
    assert load_settings(path).model == "deepseek-v4-flash"
    monkeypatch.setenv("FIRST_COMMIT_MODEL", "")
    assert load_settings(path).model == "gpt-6-luna"
