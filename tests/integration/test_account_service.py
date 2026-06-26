"""Tier-2 integration: AccountService against a real DataFlow (specs/accounts-identity.md).

NO mocking (rules/testing.md Tier 2). Real persistence; every write verified by a
subsequent read / round trip.
"""

from __future__ import annotations

import pytest

from fashionmaxxin.accounts import AccountService
from fashionmaxxin.accounts.errors import (
    AuthNotConfigured,
    EmailAlreadyRegistered,
    InvalidCredentials,
    InvalidInput,
)
from fashionmaxxin.data import build_dataflow

_SECRET = "test-jwt-secret-key-at-least-32-bytes!!"


@pytest.fixture
def svc():
    df = build_dataflow("sqlite::memory:")
    yield AccountService(df, jwt_secret=_SECRET)
    df.close()


@pytest.fixture
def svc_no_jwt():
    df = build_dataflow("sqlite::memory:")
    yield AccountService(df, jwt_secret=None)
    df.close()


# --- sign-up ----------------------------------------------------------------

@pytest.mark.integration
def test_sign_up_returns_public_user_without_hash(svc):
    user = svc.sign_up("Alice@Example.com", "s3cure-pass")
    assert user["email"] == "alice@example.com"  # normalized lower
    assert "password_hash" not in user
    assert "id" in user


@pytest.mark.integration
def test_sign_up_persists_hashed_password_not_plaintext(svc):
    svc.sign_up("bob@example.com", "plaintextpw99")
    row = svc._find_by_email("bob@example.com")
    assert row["password_hash"].startswith("pbkdf2_sha256$")
    assert "plaintextpw99" not in row["password_hash"]


@pytest.mark.integration
def test_sign_up_creates_consent_defaulted_off(svc):
    user = svc.sign_up("carol@example.com", "s3cure-pass")
    consent = svc.get_consent(user["id"])
    assert not consent["training_opt_in"]
    assert not consent["body_data_consent"]
    assert not consent["marketing_opt_in"]


@pytest.mark.integration
def test_sign_up_duplicate_email_rejected(svc):
    svc.sign_up("dup@example.com", "s3cure-pass")
    with pytest.raises(EmailAlreadyRegistered):
        svc.sign_up("dup@example.com", "other-pass")


@pytest.mark.integration
@pytest.mark.parametrize("bad_email", ["no-at-sign", "a@b", "@x.io", "x@y", ""])
def test_sign_up_invalid_email_rejected(svc, bad_email):
    with pytest.raises(InvalidInput):
        svc.sign_up(bad_email, "s3cure-pass")


@pytest.mark.integration
def test_sign_up_weak_password_rejected(svc):
    with pytest.raises(InvalidInput):
        svc.sign_up("weak@example.com", "short")


# --- login + session --------------------------------------------------------

@pytest.mark.integration
def test_login_success_issues_authenticatable_token(svc):
    svc.sign_up("login@example.com", "s3cure-pass")
    result = svc.log_in("login@example.com", "s3cure-pass")
    assert "token" in result and result["user"]["email"] == "login@example.com"
    claims = svc.authenticate(result["token"])
    assert claims is not None and claims["sub"].startswith("user:")


@pytest.mark.integration
def test_login_wrong_password_rejected(svc):
    svc.sign_up("wp@example.com", "s3cure-pass")
    with pytest.raises(InvalidCredentials):
        svc.log_in("wp@example.com", "WRONG-pass")


@pytest.mark.integration
def test_login_unknown_email_same_error_as_wrong_password(svc):
    # No user-enumeration: unknown email raises the SAME error type.
    with pytest.raises(InvalidCredentials):
        svc.log_in("nobody@example.com", "whatever-pass")


@pytest.mark.integration
def test_logout_invalidates_session(svc):
    svc.sign_up("out@example.com", "s3cure-pass")
    token = svc.log_in("out@example.com", "s3cure-pass")["token"]
    assert svc.authenticate(token) is not None
    assert svc.log_out(token) is True
    assert svc.authenticate(token) is None  # revoked server-side


@pytest.mark.integration
def test_authenticate_rejects_garbage_token(svc):
    assert svc.authenticate("not.a.jwt") is None
    assert svc.authenticate("") is None


@pytest.mark.integration
def test_login_without_jwt_secret_raises(svc_no_jwt):
    svc_no_jwt.sign_up("nojwt@example.com", "s3cure-pass")
    with pytest.raises(AuthNotConfigured):
        svc_no_jwt.log_in("nojwt@example.com", "s3cure-pass")


# --- consent ----------------------------------------------------------------

@pytest.mark.integration
def test_set_consent_updates_only_provided_flags(svc):
    user = svc.sign_up("consent@example.com", "s3cure-pass")
    updated = svc.set_consent(user["id"], training_opt_in=True)
    assert updated["training_opt_in"] in (True, 1)
    assert not updated["body_data_consent"]  # untouched, still off
    # read-back through a fresh get confirms persistence
    assert svc.get_consent(user["id"])["training_opt_in"] in (True, 1)


@pytest.mark.integration
def test_set_consent_can_revoke(svc):
    user = svc.sign_up("revoke@example.com", "s3cure-pass")
    svc.set_consent(user["id"], body_data_consent=True)
    svc.set_consent(user["id"], body_data_consent=False)
    assert not svc.get_consent(user["id"])["body_data_consent"]


@pytest.mark.integration
def test_get_consent_default_for_user_without_row(svc):
    # No-row branch: returns the all-false privacy default with a stable shape.
    consent = svc.get_consent(999_999)  # user id that never signed up
    assert consent["training_opt_in"] is False
    assert consent["body_data_consent"] is False
    assert consent["marketing_opt_in"] is False
    assert set(consent) == {  # same key shape as a persisted row
        "id", "user_id", "training_opt_in", "body_data_consent",
        "marketing_opt_in", "created_at", "updated_at",
    }


@pytest.mark.integration
def test_set_consent_create_branch_when_no_row(svc):
    # Drives the `if not rows: create` branch (no prior ConsentState row).
    updated = svc.set_consent(888_888, marketing_opt_in=True)
    assert updated["marketing_opt_in"] in (True, 1)
    assert svc.get_consent(888_888)["marketing_opt_in"] in (True, 1)


# --- regression tests for the review fixes ----------------------------------

@pytest.mark.regression
def test_unknown_email_login_runs_full_cost_verify(svc, monkeypatch):
    # H1: the timing-oracle defense requires verify_password to run (full cost)
    # even when the email is unknown — else login latency leaks registration.
    import fashionmaxxin.accounts.service as service_mod

    calls = {"n": 0}
    real = service_mod.verify_password

    def counting(password, stored):
        calls["n"] += 1
        return real(password, stored)

    monkeypatch.setattr(service_mod, "verify_password", counting)
    with pytest.raises(InvalidCredentials):
        svc.log_in("never-registered@example.com", "some-password")
    assert calls["n"] == 1  # verify ran against the real dummy hash


@pytest.mark.regression
def test_short_jwt_secret_is_treated_as_unconfigured():
    # M1: a secret below the HS256 32-byte floor must fail closed, not sign weakly.
    df = build_dataflow("sqlite::memory:")
    try:
        svc = AccountService(df, jwt_secret="too-short")  # < 32 bytes
        svc.sign_up("short@example.com", "s3cure-pass")
        with pytest.raises(AuthNotConfigured):
            svc.log_in("short@example.com", "s3cure-pass")
    finally:
        df.close()


@pytest.mark.regression
def test_reap_expired_sessions_removes_stale_rows(svc):
    # M2: expired session rows are pruned so the table stays bounded.
    svc._express.create(
        "Session",
        {"user_id": 1, "token": "expired-tok", "expires_at": "2000-01-01T00:00:00+00:00"},
    )
    svc._express.create(
        "Session",
        {"user_id": 1, "token": "future-tok", "expires_at": "2999-01-01T00:00:00+00:00"},
    )
    removed = svc._reap_expired_sessions()
    assert removed == 1
    remaining = {r["token"] for r in svc._express.list("Session")}
    assert remaining == {"future-tok"}


@pytest.mark.regression
def test_repeat_login_same_second_does_not_crash(svc):
    # L1: identical (deterministic) tokens within one second must not 500 on the
    # unique-token constraint; both logins succeed and authenticate.
    svc.sign_up("twice@example.com", "s3cure-pass")
    t1 = svc.log_in("twice@example.com", "s3cure-pass")["token"]
    t2 = svc.log_in("twice@example.com", "s3cure-pass")["token"]
    assert svc.authenticate(t1) is not None
    assert svc.authenticate(t2) is not None
