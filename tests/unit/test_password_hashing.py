"""Tier-1 tests for password hashing (specs/accounts-identity.md, security-critical).

Credential handling is 100%-coverage per rules/testing.md.
"""

from __future__ import annotations

import pytest

from fashionmaxxin.accounts.hashing import hash_password, verify_password


def test_hash_is_versioned_pbkdf2_format():
    h = hash_password("correct horse battery")
    parts = h.split("$")
    assert parts[0] == "pbkdf2_sha256"
    assert int(parts[1]) >= 600_000  # OWASP floor
    assert len(parts) == 4 and all(parts)


def test_same_password_hashes_differ_due_to_salt():
    # Distinct random salt per call -> identical passwords never collide.
    assert hash_password("same-password-x") != hash_password("same-password-x")


def test_verify_accepts_correct_password():
    h = hash_password("s3cure-passphrase")
    assert verify_password("s3cure-passphrase", h) is True


def test_verify_rejects_wrong_password():
    h = hash_password("s3cure-passphrase")
    assert verify_password("wrong-passphrase", h) is False


@pytest.mark.parametrize("bad_stored", ["", "garbage", "pbkdf2_sha256$only$three", "md5$1$a$b", None])
def test_verify_returns_false_on_malformed_stored(bad_stored):
    # A corrupt/unknown stored value must never be mistaken for a match.
    assert verify_password("anything", bad_stored) is False


def test_plaintext_never_appears_in_hash():
    h = hash_password("topsecretvalue123")
    assert "topsecretvalue123" not in h


@pytest.mark.parametrize("weak", ["", "short", "1234567"])  # < 8 chars
def test_short_password_rejected(weak):
    with pytest.raises(ValueError, match="at least"):
        hash_password(weak)


def test_eight_char_password_is_minimum_accepted():
    assert verify_password("12345678", hash_password("12345678")) is True


def test_over_long_password_rejected():
    # Bounded input surface — over 1024 chars is rejected (DoS-surface hygiene).
    with pytest.raises(ValueError, match="at most"):
        hash_password("a" * 1025)


def test_max_length_password_accepted():
    pw = "a" * 1024
    assert verify_password(pw, hash_password(pw)) is True
