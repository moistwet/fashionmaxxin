"""Configuration — `.env` is the single source of truth (no hardcoded secrets/models).

Loads `.env` once at import. Provider selection (render / measurement) and model
names are read here so call sites never hardcode them.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()  # MUST run before any os.environ access (rules/env-models.md)


def _get(name: str, default: str | None = None) -> str | None:
    val = os.environ.get(name)
    return val if val not in (None, "") else default


@dataclass(frozen=True)
class Settings:
    """Resolved runtime settings. Absent external keys are None when unset —
    the service layer degrades explicitly (self-report / "preview unavailable")
    when a key is None, rather than inventing data.
    """

    database_url: str
    # External provider selection + credentials (None until the user provisions them).
    render_provider: str | None
    render_api_key: str | None
    measurement_provider: str | None
    measurement_api_key: str | None
    affiliate_provider: str | None
    affiliate_api_key: str | None
    # LLM (Kaizen auto-tag / styling). Model names from env, never hardcoded.
    llm_model: str | None
    # Auth: JWT signing secret (HS256). None until provisioned — the auth layer
    # raises a clear error rather than signing tokens with a weak/absent secret.
    jwt_secret: str | None

    @property
    def has_render(self) -> bool:
        return bool(self.render_api_key)

    @property
    def has_measurement(self) -> bool:
        return bool(self.measurement_api_key)


def load_settings() -> Settings:
    return Settings(
        database_url=_get("DATABASE_URL", "sqlite:///fashionmaxxin.db"),
        render_provider=_get("RENDER_PROVIDER"),
        render_api_key=_get("RENDER_API_KEY"),
        measurement_provider=_get("MEASUREMENT_PROVIDER"),
        measurement_api_key=_get("MEASUREMENT_API_KEY"),
        affiliate_provider=_get("AFFILIATE_PROVIDER"),
        affiliate_api_key=_get("AFFILIATE_API_KEY"),
        llm_model=_get("DEFAULT_LLM_MODEL"),
        jwt_secret=_get("JWT_SECRET_KEY"),
    )
