"""Password hashing. Implements specs/accounts-identity.md (credential handling).

kailash provides JWT/session primitives but no password hashing, so this is owned
here. PBKDF2-HMAC-SHA256 with a per-password random salt and an OWASP-aligned
iteration count, compared in constant time. The stored format is self-describing
and versioned (`algo$iterations$salt$hash`) so a future migration to argon2id can
read old hashes and re-hash on next login without breaking anyone.

Never store or log the plaintext password; only the derived hash string leaves
this module.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets

_ALGO = "pbkdf2_sha256"
_ITERATIONS = 600_000  # OWASP 2023 floor for PBKDF2-HMAC-SHA256
_SALT_BYTES = 16
_MIN_PASSWORD_LEN = 8
_MAX_PASSWORD_LEN = 1024  # bound input surface (PBKDF2 pre-hashes over-block keys)


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def hash_password(password: str) -> str:
    """Hash a plaintext password into a self-describing, versioned string.

    Raises ValueError if the password is shorter than the policy minimum — the
    strength gate lives at the hashing boundary so no caller can store a weak one.
    """
    if not isinstance(password, str) or len(password) < _MIN_PASSWORD_LEN:
        raise ValueError(f"password must be at least {_MIN_PASSWORD_LEN} characters")
    if len(password) > _MAX_PASSWORD_LEN:
        raise ValueError(f"password must be at most {_MAX_PASSWORD_LEN} characters")
    salt = secrets.token_bytes(_SALT_BYTES)
    derived = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _ITERATIONS)
    return f"{_ALGO}${_ITERATIONS}${_b64(salt)}${_b64(derived)}"


def verify_password(password: str, stored: str) -> bool:
    """Constant-time verify a plaintext against a stored hash string.

    Returns False (never raises) on any malformed/unknown stored value, so a
    corrupt row can never be mistaken for a match.
    """
    if not isinstance(password, str) or not isinstance(stored, str):
        return False
    try:
        algo, iters, salt_b64, hash_b64 = stored.split("$")
        if algo != _ALGO:
            return False
        iterations = int(iters)
        salt = _unb64(salt_b64)
        expected = _unb64(hash_b64)
    except (ValueError, TypeError):
        return False
    derived = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return hmac.compare_digest(derived, expected)
