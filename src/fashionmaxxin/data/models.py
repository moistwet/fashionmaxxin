"""W1 DataFlow model definitions. Implements specs/data-model.md (W1 subset).

Each model is a `kailash.ModelDefinition`. Confidence is a first-class column on
Measurement, RenderResult, and FitRecommendation — never derived away on the path
to the UI (specs/data-model.md § Cross-cutting constraints). Body imagery is stored
as an encrypted *reference* only (BodyPhoto.image_ref), never the raw image.

`define_models()` returns FRESH ModelDefinition objects on every call so a model is
never shared across two DataFlow instances. FK relationships in specs/data-model.md
are the conceptual model; at the W1 persistence layer they are represented as
indexed `*_id` columns (the spec is explicit it "is the conceptual model, not DDL").
Privacy hardening (field-level classification/masking, cascade-delete) lands in
W1-26; it is intentionally NOT faked here.
"""

from __future__ import annotations

import kailash

# Field-type shorthands (kailash.FieldType factory methods).
_TEXT = kailash.FieldType.text
_INT = kailash.FieldType.integer
# NOTE: _REAL() stores single-precision (f32): 0.77 reads back ~0.76999998. Compare
# confidence / real values with a tolerance (pytest.approx / abs(a-b) < eps), NEVER
# exact equality — relevant to later fit-wiring shards.
_REAL = kailash.FieldType.real
_BOOL = kailash.FieldType.boolean
_JSON = kailash.FieldType.json


def _user() -> kailash.ModelDefinition:
    m = kailash.ModelDefinition("User", "users")
    m.field("id", _INT(), primary_key=True)
    m.field("email", _TEXT(), required=True, unique=True, index=True)
    m.field("password_hash", _TEXT(), required=True)
    m.field("display_name", _TEXT(), nullable=True)
    m.auto_timestamps()
    return m


def _session() -> kailash.ModelDefinition:
    m = kailash.ModelDefinition("Session", "sessions")
    m.field("id", _INT(), primary_key=True)
    m.field("user_id", _INT(), required=True, index=True)
    m.field("token", _TEXT(), required=True, unique=True, index=True)
    m.field("expires_at", _TEXT(), nullable=True)  # ISO-8601 string
    m.auto_timestamps()
    return m


def _consent_state() -> kailash.ModelDefinition:
    m = kailash.ModelDefinition("ConsentState", "consent_states")
    m.field("id", _INT(), primary_key=True)
    m.field("user_id", _INT(), required=True, unique=True, index=True)  # 1-1 User
    # All consent opt-ins default OFF (specs/accounts-identity.md consent default).
    # Per-consent granted_at/revoked_at audit history is a W1-26 privacy concern;
    # auto_timestamps gives a coarse last-changed time here.
    m.field("training_opt_in", _BOOL(), default_value=False)
    m.field("body_data_consent", _BOOL(), default_value=False)
    m.field("marketing_opt_in", _BOOL(), default_value=False)
    m.auto_timestamps()
    return m


def _body_profile() -> kailash.ModelDefinition:
    m = kailash.ModelDefinition("BodyProfile", "body_profiles")
    m.field("id", _INT(), primary_key=True)
    m.field("user_id", _INT(), required=True, unique=True, index=True)  # 1-1 User
    m.field("height_cm", _REAL(), nullable=True)
    m.field("weight_kg", _REAL(), nullable=True)
    m.field("usual_size", _TEXT(), nullable=True)
    m.field("source", _TEXT(), default_value="self_report")
    # Versioned: FitRecommendation pins the body-profile version it was computed
    # against (specs/data-model.md FitRecommendation note).
    m.field("version", _INT(), default_value=1)
    m.auto_timestamps()
    return m


def _measurement() -> kailash.ModelDefinition:
    m = kailash.ModelDefinition("Measurement", "measurements")
    m.field("id", _INT(), primary_key=True)
    m.field("body_profile_id", _INT(), required=True, index=True)
    m.field("point", _TEXT(), required=True)  # fit.types.FitPoint value
    m.field("value_cm", _REAL(), required=True)
    m.field("confidence", _REAL(), default_value=0.5)  # first-class
    m.field("source", _TEXT(), default_value="self_report")
    m.auto_timestamps()
    return m


def _body_photo() -> kailash.ModelDefinition:
    m = kailash.ModelDefinition("BodyPhoto", "body_photos")
    m.field("id", _INT(), primary_key=True)
    m.field("user_id", _INT(), required=True, index=True)
    # Encrypted reference only — never the raw image (specs/data-model.md).
    m.field("image_ref", _TEXT(), required=True)
    m.field("purpose", _TEXT(), default_value="measurement")
    m.auto_timestamps()
    return m


def _closet_item() -> kailash.ModelDefinition:
    m = kailash.ModelDefinition("ClosetItem", "closet_items")
    m.field("id", _INT(), primary_key=True)
    m.field("user_id", _INT(), required=True, index=True)
    m.field("category", _TEXT(), required=True, index=True)
    m.field("color", _TEXT(), nullable=True)
    m.field("brand", _TEXT(), nullable=True)
    m.field("fabric", _TEXT(), nullable=True)
    m.field("size_label", _TEXT(), nullable=True)  # brand+size; a known-fitting ref (fit-sizing.md)
    m.field("image_ref", _TEXT(), nullable=True)
    m.field("tag_confidence", _REAL(), default_value=0.0)  # auto-tag confidence
    m.field("tag_status", _TEXT(), default_value="pending")  # pending|confirmed|low_confidence
    # active | archived | listed_for_resale (specs/digital-closet.md ClosetItem.status).
    # listed_for_resale is set by the W3 resale flow; W1 closet uses active|archived.
    m.field("status", _TEXT(), default_value="active", index=True)
    m.auto_timestamps()
    return m


def _market_item() -> kailash.ModelDefinition:
    m = kailash.ModelDefinition("MarketItem", "market_items")
    m.field("id", _INT(), primary_key=True)
    # affiliate feed id — NOT unique yet; W1-16 catalog ingestion decides
    # upsert-on-external_id vs allow-duplicates before turning this unique.
    m.field("external_id", _TEXT(), index=True)
    m.field("title", _TEXT(), required=True)
    m.field("brand", _TEXT(), nullable=True, index=True)
    m.field("category", _TEXT(), nullable=True, index=True)
    m.field("price_cents", _INT(), nullable=True)
    m.field("currency", _TEXT(), default_value="USD")
    m.field("buy_url", _TEXT(), nullable=True)
    m.field("image_ref", _TEXT(), nullable=True)
    m.field("source", _TEXT(), default_value="affiliate")
    m.auto_timestamps()
    return m


def _render_result() -> kailash.ModelDefinition:
    m = kailash.ModelDefinition("RenderResult", "render_results")
    m.field("id", _INT(), primary_key=True)
    m.field("user_id", _INT(), required=True, index=True)
    # Cache key = (person photo version, garment, category) per specs/virtual-tryon.md.
    m.field("person_version", _TEXT(), required=True, index=True)
    m.field("garment_ref", _TEXT(), required=True, index=True)
    m.field("category", _TEXT(), required=True)
    m.field("cache_key", _TEXT(), required=True, unique=True, index=True)
    m.field("image_ref", _TEXT(), required=True)
    m.field("confidence", _REAL(), default_value=0.0)  # first-class
    m.field("provider", _TEXT(), nullable=True)
    m.field("latency_ms", _INT(), nullable=True)
    m.auto_timestamps()
    return m


def _fit_recommendation() -> kailash.ModelDefinition:
    m = kailash.ModelDefinition("FitRecommendation", "fit_recommendations")
    m.field("id", _INT(), primary_key=True)
    m.field("user_id", _INT(), required=True, index=True)
    m.field("body_profile_version", _INT(), required=True)  # versioned pin
    m.field("garment_ref", _TEXT(), required=True)  # MarketItem|ClosetItem ref
    m.field("garment_source", _TEXT(), default_value="catalog")  # catalog|closet
    m.field("recommended_size", _TEXT(), nullable=True)  # None when low_data
    m.field("confidence", _REAL(), default_value=0.0)  # first-class
    m.field("fit_preference", _TEXT(), default_value="regular")
    m.field("low_data", _BOOL(), default_value=False)
    m.field("rationale", _TEXT(), nullable=True)
    m.field("per_point_json", _JSON(), nullable=True)  # serialized PointFit list
    m.auto_timestamps()
    return m


# Builders in dependency order (Users first; derived entities after).
_BUILDERS = (
    _user,
    _session,
    _consent_state,
    _body_profile,
    _measurement,
    _body_photo,
    _closet_item,
    _market_item,
    _render_result,
    _fit_recommendation,
)

# Public model-name list (matches ModelDefinition names above), for health/audit.
ALL_MODEL_NAMES = (
    "User",
    "Session",
    "ConsentState",
    "BodyProfile",
    "Measurement",
    "BodyPhoto",
    "ClosetItem",
    "MarketItem",
    "RenderResult",
    "FitRecommendation",
)


def define_models() -> list[kailash.ModelDefinition]:
    """Return fresh ModelDefinition objects for the full W1 model set."""
    return [build() for build in _BUILDERS]
