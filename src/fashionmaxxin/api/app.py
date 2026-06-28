"""Nexus app factory (W1-18/19). Exposes the W1 services as a multi-channel
(API + CLI + MCP) platform — framework-first via kailash.nexus, no raw HTTP.

`build_app()` wires a DataFlow, constructs the handlers, and registers each on a
NexusApp. The same registration serves all three channels (specs/_index.md
cross-cutting: one deployment). Run with `build_app().start()`.
"""

from __future__ import annotations

import functools
import logging

import kailash
from kailash.nexus import NexusApp, NexusConfig

from ..data import build_dataflow
from ..observability import configure_logging, new_correlation_id
from .handlers import ApiHandlers

logger = logging.getLogger(__name__)


def _with_correlation(name, func):
    """Wrap a handler so each call gets a fresh correlation_id bound for its scope
    (rules/observability.md Rule 2 — every log line in the call carries the id)."""

    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        new_correlation_id()
        return func(*args, **kwargs)

    wrapper.__name__ = name
    return wrapper

# (handler_name, ApiHandlers method, description). Public handlers take no token;
# protected handlers take a session token as their first parameter.
_HANDLER_SPECS = [
    ("health", "health", "Service + data-layer liveness."),
    ("signup", "signup", "Create an account (email + password)."),
    ("login", "login", "Authenticate; returns a session token."),
    ("logout", "logout", "Invalidate a session token."),
    ("get_consent", "get_consent", "Read the user's consent flags."),
    ("set_consent", "set_consent", "Update consent flags (training/body-data/marketing)."),
    ("get_profile", "get_profile", "Read the user's body profile + measurements."),
    ("update_profile", "update_profile", "Self-report height/weight -> derived measurements."),
    ("correct_measurement", "correct_measurement", "Manually correct one measurement (authoritative)."),
    ("closet_add", "closet_add", "Add an owned item to the closet."),
    ("closet_list", "closet_list", "List/filter closet items."),
    ("closet_get", "closet_get", "Get one closet item."),
    ("closet_update", "closet_update", "Edit a closet item's attributes."),
    ("closet_archive", "closet_archive", "Archive a closet item."),
    ("closet_delete", "closet_delete", "Permanently delete a closet item."),
    ("fit_recommend", "fit_recommend", "Recommend a size for a garment vs the body profile."),
    ("fit_list", "fit_list", "List the user's persisted fit recommendations."),
    ("privacy_export", "privacy_export", "Export everything stored about the caller."),
    ("privacy_delete_body_data", "privacy_delete_body_data", "Delete all body data + derived artifacts."),
]


def build_app(
    dataflow: kailash.DataFlow | None = None,
    *,
    settings=None,
    cors_origins: list[str] | None = None,
    rate_limit_per_min: int = 120,
) -> NexusApp:
    """Construct a wired NexusApp. Pass a DataFlow for tests; otherwise one is
    built from `.env`. Port + secrets come from settings (`.env` single source)."""
    if settings is None:
        from ..config import load_settings

        settings = load_settings()
    configure_logging()  # structured JSON logs + correlation-id support (W1-25)
    if dataflow is None:
        dataflow = build_dataflow(settings.database_url)

    handlers = ApiHandlers(dataflow, settings=settings)
    app = NexusApp(config=NexusConfig())

    for name, method_name, description in _HANDLER_SPECS:
        bound = _with_correlation(method_name, getattr(handlers, method_name))
        app.register_handler(name, bound, description=description, auto_params=True)

    # Hardening (specs Nexus security: rate limiting + CORS configured, not open).
    app.add_rate_limit(max_requests=rate_limit_per_min, window_secs=60)
    app.add_cors(origins=cors_origins or ["http://localhost:8081", "http://localhost:19006"])

    logger.info("api.build", extra={"handlers": app.handler_count, "mode": "real"})
    return app


def main() -> None:  # pragma: no cover - process entrypoint
    build_app().start()
