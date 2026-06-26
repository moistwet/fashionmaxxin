"""DataFlow factory + connection helpers. Implements specs/data-model.md.

Single entry point for building a wired DataFlow: `build_dataflow()` registers the
full W1 model set and creates tables. The SQLite URL is normalized so file-backed
databases are *created* if missing — kailash 4.18.0's underlying sqlx driver opens
existing files only unless the URL carries `?mode=rwc`, otherwise raising
"unable to open database file" (verified 2026-06-26, journal 0008). In-memory
(`sqlite::memory:`) is left untouched.
"""

from __future__ import annotations

import logging
import re

import kailash

from ..config import load_settings
from .models import ALL_MODEL_NAMES, define_models

logger = logging.getLogger(__name__)

# Masks `scheme://user:pass@host` -> `scheme://***@host` in any string. A failed
# Postgres/MySQL connection raises an exception whose text can embed the full DSN
# (credentials included); this strips them before the text is logged
# (rules/observability.md §6.2 canonical mask form).
_CRED_URL_RE = re.compile(r"([a-zA-Z][a-zA-Z0-9+.\-]*://)[^/\s:@]+:[^/\s@]+@")


def _redact_credentials(text: str) -> str:
    return _CRED_URL_RE.sub(r"\1***@", text)


def normalize_db_url(url: str) -> str:
    """Append `?mode=rwc` to file-backed SQLite URLs that lack a mode flag.

    `sqlite::memory:` and non-sqlite URLs are returned unchanged. Postgres/MySQL
    URLs (used in Tier-2/3 / production) need no rewrite.
    """
    if not url.startswith("sqlite:"):
        return url
    if ":memory:" in url:
        return url
    if "mode=" in url:
        return url
    sep = "&" if "?" in url else "?"
    return f"{url}{sep}mode=rwc"


def build_dataflow(
    url: str | None = None,
    *,
    auto_migrate: bool = True,
) -> kailash.DataFlow:
    """Build a DataFlow with every W1 model registered.

    `url` defaults to `Settings.database_url` from `.env`. With `auto_migrate=True`
    (default) DataFlow creates/updates the schema for the registered models — the
    framework's zero-config path, and the ONLY path that works for in-memory
    SQLite (an explicit `create_tables()` races the per-connection in-memory pool
    and fails "no such table"). Pass `auto_migrate=False` to attach to a database
    whose tables already exist (e.g. reconnecting to a populated file).

    Production Postgres migration discipline (rules/schema-migration.md numbered
    migrations) is revisited when Postgres lands; W1 dev runs on auto-migrated
    SQLite. Never logs the raw URL (it may carry credentials) — only the
    DataFlow's own redacted form.
    """
    if url is None:
        url = load_settings().database_url
    resolved = normalize_db_url(url)

    df = kailash.DataFlow(resolved, auto_migrate=auto_migrate)
    for model in define_models():
        df.register_model(model)

    logger.info(
        "dataflow.build",
        extra={
            "db": df.database_url_redacted(),
            "models": len(ALL_MODEL_NAMES),
            "auto_migrate": auto_migrate,
            "mode": "real",
        },
    )
    return df


def health_report(df: kailash.DataFlow) -> dict:
    """Liveness report for the data layer: connectivity + registered models.

    Returns a JSON-serializable dict suitable for a `/health` endpoint. `status`
    is "ok" only when the connection check succeeds.
    """
    connected = False
    failed = False
    try:
        connected = bool(df.health_check())
    except Exception as exc:  # surface, never swallow (rules/observability.md)
        failed = True
        # Redact credentials before logging — a Postgres/MySQL connect error can
        # embed the full DSN. Never put the raw exception in the client report.
        logger.warning(
            "dataflow.health.error",
            extra={"error": _redact_credentials(str(exc))},
        )

    report = {
        "status": "ok" if connected else "degraded",
        "db_connected": connected,
        "db": df.database_url_redacted(),
        "models_registered": list(ALL_MODEL_NAMES),
    }
    if failed:
        # Generic, client-safe message; the redacted detail stays in the server log.
        report["error"] = "health check failed"
    return report
