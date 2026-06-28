"""Observability — structured logging + correlation IDs (W1-25).

Implements 02-plans/01-architecture.md §observability + rules/observability.md:
every log line is structured (JSON) and carries a correlation_id bound for the
scope of one request/handler call, so a multi-step call can be traced across the
service layers. Services already emit `logger.<level>(event, extra={...})`; this
module makes those render as structured JSON with the correlation_id attached —
no per-service refactor needed.

NEVER logs secrets/PII: this configures FORMAT only; the services are responsible
for never putting a token/password/measurement-value in `extra` (they don't).
"""

from __future__ import annotations

import contextvars
import json
import logging
import uuid

# Bound per request/handler call; empty string when outside any bound scope.
_correlation_id: contextvars.ContextVar[str] = contextvars.ContextVar(
    "correlation_id", default=""
)

# LogRecord attributes that are not caller-supplied `extra` fields.
_RESERVED = set(
    vars(logging.makeLogRecord({})).keys()
) | {"message", "asctime", "correlation_id", "taskName"}


def new_correlation_id() -> str:
    """Generate + bind a fresh correlation id for the current context. Returns it."""
    cid = uuid.uuid4().hex
    _correlation_id.set(cid)
    return cid


def set_correlation_id(value: str) -> None:
    _correlation_id.set(value or "")


def get_correlation_id() -> str:
    return _correlation_id.get()


class CorrelationIdFilter(logging.Filter):
    """Inject the current correlation_id onto every record (empty if unbound)."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.correlation_id = _correlation_id.get()
        return True


class JsonFormatter(logging.Formatter):
    """Render a record as a single structured JSON line: time/level/logger/event/
    correlation_id + any caller `extra` fields. Non-JSON-serializable values are
    coerced to str so a stray object never crashes logging."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"),
            "level": record.levelname,
            "logger": record.name,
            "event": record.getMessage(),
            "correlation_id": getattr(record, "correlation_id", ""),
        }
        for key, value in record.__dict__.items():
            if key not in _RESERVED and not key.startswith("_"):
                payload[key] = value
        if record.exc_info:
            payload["exc_info"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


_configured = False


def configure_logging(level: str = "INFO", *, json_output: bool = True) -> None:
    """Install the correlation-id filter + structured formatter on the root logger.
    Idempotent — safe to call once at app start (build_app calls it)."""
    global _configured
    root = logging.getLogger()
    root.setLevel(level)
    if _configured:
        return
    handler = logging.StreamHandler()
    handler.addFilter(CorrelationIdFilter())
    handler.setFormatter(
        JsonFormatter() if json_output else logging.Formatter(
            "%(asctime)s %(levelname)s %(name)s [%(correlation_id)s] %(message)s"
        )
    )
    root.handlers.clear()
    root.addHandler(handler)
    _configured = True
