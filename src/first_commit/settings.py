from __future__ import annotations

import os
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator

from .pricing import PriceVersion, known_prices

PREFIX = "FIRST_COMMIT_"
API_KEY_NAME = f"{PREFIX}COSMOSIN_API_KEY"
API_KEY_PREFIX = "sk-cos-"
ENV_FILE_NAME = f"{PREFIX}ENV_FILE"
PUPUK_NAMES = {"PUPUK_KEY": "pupuk_key", "PUPUK_URL": "pupuk_url"}
PUPUK = "pupuk"
SHORTEST_DAY = Decimal(1) / 60
LONGEST_DAY = Decimal(30 * 24 * 60)


def day_minutes(value: Any) -> Decimal:
    """Satu-satunya pemeriksaan panjang hari, dipakai CLI, env, preflight dan penjaga."""
    try:
        minutes = Decimal(str(value))
    except (InvalidOperation, ValueError):
        minutes = Decimal("NaN")
    if not (minutes.is_finite() and SHORTEST_DAY <= minutes <= LONGEST_DAY):
        raise ValueError(f"menit per hari simulasi harus antara 1 detik dan 30 hari (43200 menit), bukan {value}")
    return minutes


class Settings(BaseModel):
    model_config = ConfigDict(frozen=True, hide_input_in_errors=True)

    model: str | None = None
    live: bool = False
    cycle_cap_usd: Decimal | None = Field(default=None, gt=0)
    run_cap_usd: Decimal = Field(default=Decimal("0.05"), gt=0)
    run_cap_calls: int = Field(default=5, ge=1)
    seed: int = 42
    minutes_per_day: Decimal = Decimal(60)
    variant: Literal["kontrol", "pelapukan", "panduan", "gabungan", "rencana", "luas", "guna", "luas-guna", "berbagi", "bersama", "berkas", "ingatan", "merapikan", "coretan", "pemeriksa", "bicara", "kotak", "kelola"] = "gabungan"
    stop_at: datetime | None = None
    api_key: SecretStr | None = None
    pupuk_key: SecretStr | None = None
    pupuk_url: str | None = None
    token_cap: int | None = Field(default=None, ge=1)
    last_day: int | None = Field(default=None, ge=1)
    budget_off: bool = False
    continue_from: Path | None = None

    @field_validator("minutes_per_day", mode="before")
    @classmethod
    def _day_length(cls, value: Any) -> Decimal:
        return day_minutes(value)

    @field_validator("stop_at")
    @classmethod
    def _aware(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.tzinfo is None:
            raise ValueError("tulis zona waktu, misalnya 2027-01-31T00:00:00+00:00")
        return value

    @field_validator("model")
    @classmethod
    def _known_model(cls, value: str | None) -> str | None:
        if value is not None and value not in known_prices():
            raise ValueError("model tidak ada di katalog tarif, lihat first-commit models")
        return value

    @field_validator("api_key")
    @classmethod
    def _cosmosin_key(cls, value: SecretStr | None) -> SecretStr | None:
        if value is not None and not value.get_secret_value().startswith(API_KEY_PREFIX):
            raise ValueError(f"{API_KEY_NAME} harus diawali {API_KEY_PREFIX}")
        return value

    @property
    def price(self) -> PriceVersion | None:
        return known_prices()[self.model] if self.model else None

    @property
    def uses_pupuk(self) -> bool:
        return self.price is not None and self.price.provider_id == PUPUK

    def missing_for_live(self) -> list[str]:
        missing = []
        if self.price is None:
            missing.append(f"{PREFIX}MODEL")
        if self.uses_pupuk:
            missing += [name for name, field in PUPUK_NAMES.items() if getattr(self, field) is None]
            if self.token_cap is None:
                missing.append(f"{PREFIX}TOKEN_CAP")
        elif self.api_key is None:
            missing.append(API_KEY_NAME)
        if self.cycle_cap_usd is None:
            missing.append(f"{PREFIX}CYCLE_CAP_USD")
        if not self.live:
            missing.append(f"{PREFIX}LIVE=on")
        return missing


def read_env_file(path: Path) -> dict[str, str]:
    values = {}
    if not path.is_file():
        return values
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        name, separator, value = line.strip().partition("=")
        if separator and not name.startswith("#"):
            values[name.strip()] = value.split(" #", 1)[0].strip().strip("\"'")
    return values


def load_settings(path: Path | None = None) -> Settings:
    path, values = path or Path(os.environ.get(ENV_FILE_NAME) or ".env"), {}
    for source in (read_env_file(path), os.environ):
        values.update({name: value for name, value in source.items() if (name.startswith(PREFIX) or name in PUPUK_NAMES) and value})
    fields = {
        name: values[PREFIX + name.upper()]
        for name in Settings.model_fields
        if name not in ("api_key", *PUPUK_NAMES.values()) and PREFIX + name.upper() in values
    }
    if API_KEY_NAME in values:
        fields["api_key"] = SecretStr(values[API_KEY_NAME])
    fields |= {field: values[name] for name, field in PUPUK_NAMES.items() if name in values}
    return Settings(**fields)
