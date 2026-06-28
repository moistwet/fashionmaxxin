"""Tier-1: structured logging + correlation-id support (W1-25)."""

import json
import logging

from fashionmaxxin.observability import (
    CorrelationIdFilter,
    JsonFormatter,
    get_correlation_id,
    new_correlation_id,
    set_correlation_id,
)


def _record(msg="event.test", **extra):
    rec = logging.LogRecord("t", logging.INFO, __file__, 1, msg, None, None)
    for k, v in extra.items():
        setattr(rec, k, v)
    return rec


def test_correlation_id_roundtrip():
    set_correlation_id("")
    assert get_correlation_id() == ""
    cid = new_correlation_id()
    assert cid and get_correlation_id() == cid


def test_filter_injects_correlation_id():
    set_correlation_id("abc123")
    rec = _record()
    assert CorrelationIdFilter().filter(rec) is True
    assert rec.correlation_id == "abc123"


def test_json_formatter_includes_event_and_extra():
    set_correlation_id("cid-1")
    rec = _record("body_profile.updated", user_id=7, version=2, correlation_id="cid-1")
    out = json.loads(JsonFormatter().format(rec))
    assert out["event"] == "body_profile.updated"
    assert out["level"] == "INFO"
    assert out["user_id"] == 7
    assert out["version"] == 2
    assert out["correlation_id"] == "cid-1"


def test_json_formatter_coerces_unserializable():
    rec = _record("x", weird=object())  # not JSON-serializable
    out = json.loads(JsonFormatter().format(rec))  # must not raise
    assert "weird" in out and isinstance(out["weird"], str)
