"""Tier-2 integration: the Nexus API handlers against a real DataFlow
(specs/accounts-identity.md + all W1 specs; W1-18/19).

NO mocking (rules/testing.md Tier 2). The handler callables are exercised against
real services + real persistence; writes verified by read-back. Auth is real
(session token -> AccountService.authenticate). build_app() registration is
verified separately.
"""

from __future__ import annotations

import pytest

from fashionmaxxin.api import ApiHandlers, AuthRequired, build_app
from fashionmaxxin.api.errors import ApiInvalidInput
from fashionmaxxin.config import Settings
from fashionmaxxin.data import build_dataflow

_SECRET = "test-jwt-secret-key-at-least-32-bytes!!"


def _settings() -> Settings:
    return Settings(
        database_url="sqlite::memory:",
        render_provider=None,
        render_api_key=None,
        measurement_provider=None,
        measurement_api_key=None,
        affiliate_provider=None,
        affiliate_api_key=None,
        llm_model=None,
        jwt_secret=_SECRET,
    )


def _chart() -> dict:
    return {
        "brand": "Uniqlo",
        "fit_type": "regular",
        "sizes": [
            {"label": "S", "dimensions": {"chest": {"min_cm": 88, "max_cm": 93}}},
            {"label": "M", "dimensions": {"chest": {"min_cm": 96, "max_cm": 101}}},
            {"label": "L", "dimensions": {"chest": {"min_cm": 104, "max_cm": 109}}},
        ],
    }


@pytest.fixture
def api():
    df = build_dataflow("sqlite::memory:")
    yield ApiHandlers(df, settings=_settings())
    df.close()


def _token(api, email="a@example.com", password="s3cure-pass"):
    api.signup(email, password)
    return api.login(email, password)["token"]


# --- registration -----------------------------------------------------------

@pytest.mark.integration
def test_build_app_registers_all_handlers():
    df = build_dataflow("sqlite::memory:")
    try:
        app = build_app(df, settings=_settings())
        assert app.handler_count == 19
        names = {h["name"] for h in app.get_registered_handlers()}
        assert {"health", "signup", "login", "get_profile", "closet_add", "fit_recommend"} <= names
    finally:
        df.close()


# --- full authenticated flow ------------------------------------------------

@pytest.mark.integration
def test_full_core_loop_flow(api):
    token = _token(api)
    # body profile
    prof = api.update_profile(token, height_cm=178, weight_kg=75)
    assert prof["measurements"]  # derived set present
    read = api.get_profile(token)
    assert read["exists"] is True
    assert read["version"] == 1
    # closet
    item = api.closet_add(token, category="top", color="navy", brand="Uniqlo")
    listing = api.closet_list(token)
    assert listing["count"] == 1
    assert listing["items"][0]["id"] == item["id"]
    # fit
    rec = api.fit_recommend(token, garment_ref="cat:1", size_chart=_chart())
    assert rec["recommended_size"] in {"S", "M", "L"}
    assert api.fit_list(token)["count"] == 1


@pytest.mark.integration
def test_health_is_public(api):
    report = api.health()
    assert report["status"] in {"ok", "degraded"}


@pytest.mark.integration
def test_login_wrong_password_rejected(api):
    from fashionmaxxin.accounts.errors import InvalidCredentials

    api.signup("b@example.com", "rightpass123")
    with pytest.raises(InvalidCredentials):
        api.login("b@example.com", "wrongpass123")


# --- auth enforcement -------------------------------------------------------

@pytest.mark.integration
@pytest.mark.parametrize("bad", ["", "not-a-real-token", "x.y.z"])
def test_protected_handlers_reject_bad_token(api, bad):
    with pytest.raises(AuthRequired):
        api.get_profile(bad)
    with pytest.raises(AuthRequired):
        api.closet_list(bad)
    with pytest.raises(AuthRequired):
        api.update_profile(bad, height_cm=175, weight_kg=70)


@pytest.mark.integration
def test_logout_revokes_token(api):
    token = _token(api)
    assert api.get_profile(token)["exists"] is False  # no profile yet, but authed
    api.logout(token)
    with pytest.raises(AuthRequired):
        api.get_profile(token)  # revoked


# --- cross-user isolation ---------------------------------------------------

@pytest.mark.integration
def test_cross_user_isolation_through_api(api):
    tok_a = _token(api, "alice@example.com", "alicepass123")
    tok_b = _token(api, "bob@example.com", "bobpass1234")
    item = api.closet_add(tok_a, category="dress")
    # Bob sees nothing of Alice's and cannot fetch her item.
    assert api.closet_list(tok_b)["count"] == 0
    from fashionmaxxin.closet.errors import ClosetItemNotFound

    with pytest.raises(ClosetItemNotFound):
        api.closet_get(tok_b, item["id"])


# --- payload parsing --------------------------------------------------------

@pytest.mark.integration
def test_fit_recommend_rejects_bad_size_chart(api):
    token = _token(api)
    api.update_profile(token, height_cm=178, weight_kg=75)
    with pytest.raises(ApiInvalidInput):
        api.fit_recommend(token, garment_ref="cat:1", size_chart={"brand": "X"})  # no sizes


@pytest.mark.integration
@pytest.mark.regression
def test_fit_recommend_rejects_non_dict_dimensions(api):
    # Security MEDIUM-1: a non-dict `dimensions` must raise ApiInvalidInput (clean
    # 400), not an uncaught AttributeError (500).
    token = _token(api)
    api.update_profile(token, height_cm=178, weight_kg=75)
    bad = {"brand": "X", "sizes": [{"label": "M", "dimensions": ["chest"]}]}
    with pytest.raises(ApiInvalidInput):
        api.fit_recommend(token, garment_ref="cat:1", size_chart=bad)


@pytest.mark.integration
def test_correct_measurement_rejects_bad_point(api):
    token = _token(api)
    api.update_profile(token, height_cm=178, weight_kg=75)
    with pytest.raises(ApiInvalidInput):
        api.correct_measurement(token, point="elbow", value_cm=30)
