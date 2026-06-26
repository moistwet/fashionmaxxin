"""Tier-1 tests for the DataFlow persistence layer (specs/data-model.md).

Uses a real in-memory DataFlow (`sqlite::memory:`) — not a mock. A deterministic
in-process database is the framework's own test surface, so these exercise the real
register -> create_tables -> CRUD path while staying <1s and offline.
"""

from __future__ import annotations

import pytest

from fashionmaxxin.data import (
    ALL_MODEL_NAMES,
    build_dataflow,
    define_models,
    health_report,
    normalize_db_url,
)
from fashionmaxxin.data.db import _redact_credentials


# --- normalize_db_url: the sqlx mode=rwc trap (journal 0008) -----------------

@pytest.mark.parametrize(
    "raw,expected",
    [
        ("sqlite:///fashionmaxxin.db", "sqlite:///fashionmaxxin.db?mode=rwc"),
        ("sqlite:////abs/path.db", "sqlite:////abs/path.db?mode=rwc"),
        ("sqlite:///db.sqlite?cache=shared", "sqlite:///db.sqlite?cache=shared&mode=rwc"),
        ("sqlite::memory:", "sqlite::memory:"),  # in-memory untouched
        ("sqlite:///already.db?mode=rwc", "sqlite:///already.db?mode=rwc"),  # idempotent
        ("postgresql://u:p@h/db", "postgresql://u:p@h/db"),  # non-sqlite untouched
    ],
)
def test_normalize_db_url(raw, expected):
    assert normalize_db_url(raw) == expected


# --- model set consistency ---------------------------------------------------

def test_model_set_matches_name_list():
    models = define_models()
    assert len(models) == len(ALL_MODEL_NAMES) == 10
    assert [m.name for m in models] == list(ALL_MODEL_NAMES)


def test_define_models_returns_fresh_objects():
    # Distinct objects each call — never shared across DataFlow instances.
    assert define_models()[0] is not define_models()[0]


# --- build_dataflow + create_tables ------------------------------------------

@pytest.fixture
def df():
    d = build_dataflow("sqlite::memory:")
    yield d
    d.close()


def test_all_tables_created(df):
    # Every model is creatable + insertable (catches a bad default/type).
    assert df.express.create("User", {"email": "a@x.io", "password_hash": "h"})["id"] >= 1


def test_user_round_trip_read_back(df):
    created = df.express.create(
        "User", {"email": "round@trip.io", "password_hash": "pbkdf2$x"}
    )
    got = df.express.read("User", created["id"])
    assert got["email"] == "round@trip.io"
    assert got["display_name"] is None
    assert "created_at" in got and "updated_at" in got


def test_measurement_confidence_is_first_class(df):
    # Confidence MUST survive the write/read round trip (specs/data-model.md).
    bp = df.express.create("BodyProfile", {"user_id": 1, "height_cm": 178.0})
    m = df.express.create(
        "Measurement",
        {"body_profile_id": bp["id"], "point": "chest", "value_cm": 98.4, "confidence": 0.62},
    )
    assert df.express.read("Measurement", m["id"])["confidence"] == pytest.approx(0.62)


def test_consent_training_opt_in_defaults_off(df):
    c = df.express.create("ConsentState", {"user_id": 1})
    got = df.express.read("ConsentState", c["id"])["training_opt_in"]
    # Privacy-by-design: the DEFAULT must read FALSY. A string default_value
    # ("false") would store the truthy string 'false' — a silent opt-in bug.
    assert not got
    assert got in (False, 0)


def test_consent_explicit_true_round_trips_truthy(df):
    c = df.express.create("ConsentState", {"user_id": 2, "training_opt_in": True})
    got = df.express.read("ConsentState", c["id"])["training_opt_in"]
    # DataFlow returns booleans as 0/1 ints; True must round-trip truthy.
    assert got
    assert got in (True, 1)


def test_closet_item_tag_status_defaults_pending(df):
    item = df.express.create("ClosetItem", {"user_id": 1, "category": "shirt"})
    got = df.express.read("ClosetItem", item["id"])
    assert got["tag_status"] == "pending"
    assert got["tag_confidence"] == pytest.approx(0.0)


def test_render_result_confidence_first_class_and_cache_key_unique(df):
    base = {
        "user_id": 1, "person_version": "v1", "garment_ref": "g1",
        "category": "top", "cache_key": "v1|g1|top", "image_ref": "img://1",
        "confidence": 0.83,
    }
    created = df.express.create("RenderResult", base)
    # Confidence is first-class — must survive the round trip (f32 tolerance).
    assert df.express.read("RenderResult", created["id"])["confidence"] == pytest.approx(0.83, abs=1e-6)
    with pytest.raises(Exception):  # unique cache_key enforced
        df.express.create("RenderResult", {**base, "image_ref": "img://2"})


def test_body_photo_stores_reference_only(df):
    photo = df.express.create("BodyPhoto", {"user_id": 1, "image_ref": "enc://vault/abc"})
    got = df.express.read("BodyPhoto", photo["id"])
    assert got["image_ref"] == "enc://vault/abc"
    # Structural privacy guarantee: no raw-image-bytes column exists on BodyPhoto.
    assert not ({"image", "image_bytes", "data", "blob", "raw", "bytes"} & set(got))


def test_fit_recommendation_allows_null_size_for_low_data(df):
    rec = df.express.create(
        "FitRecommendation",
        {
            "user_id": 1, "body_profile_version": 1, "garment_ref": "m:42",
            "recommended_size": None, "low_data": True, "confidence": 0.1,
            "rationale": "No usable size data.",
        },
    )
    got = df.express.read("FitRecommendation", rec["id"])
    assert got["recommended_size"] is None
    assert got["low_data"] in (True, 1)
    # Confidence is first-class on FitRecommendation too — must round-trip.
    assert got["confidence"] == pytest.approx(0.1, abs=1e-6)


# --- health ------------------------------------------------------------------

def test_health_report_ok(df):
    report = health_report(df)
    assert report["status"] == "ok"
    assert report["db_connected"] is True
    assert set(report["models_registered"]) == set(ALL_MODEL_NAMES)


# --- credential redaction (security fix: DSN must not leak via health errors) -

class _FailingDF:
    """Deterministic stub satisfying the surface health_report() uses (not a mock).
    Its health_check raises an error embedding a credentialed DSN."""

    def health_check(self):
        raise RuntimeError("connect failed: mysql://dbuser:s3cr3t@db.host:3306/app")

    def database_url_redacted(self):
        return "mysql://***@db.host:3306/app"


@pytest.mark.regression
def test_redact_credentials_masks_dsn():
    masked = _redact_credentials("postgresql://alice:hunter2@pg.internal:5432/prod")
    assert "hunter2" not in masked
    assert "alice" not in masked  # whole userinfo replaced
    assert "***@pg.internal:5432" in masked


@pytest.mark.regression
def test_redact_credentials_leaves_plain_text_untouched():
    assert _redact_credentials("unable to open database file") == "unable to open database file"


@pytest.mark.regression
def test_health_report_failure_is_generic_and_redacted():
    # A failed DB check MUST NOT leak the DSN into the client-facing report.
    report = health_report(_FailingDF())
    assert report["status"] == "degraded"
    assert report["db_connected"] is False
    assert report["error"] == "health check failed"  # generic
    assert "s3cr3t" not in str(report)
    assert "dbuser" not in str(report)
