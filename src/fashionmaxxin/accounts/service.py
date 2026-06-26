"""Account service. Implements specs/accounts-identity.md (W1-03 + W1-04 wiring).

The auth logic on top of the framework primitives: DataFlow for persistence
(User / Session / ConsentState) and kailash.JwtConfig for token issue/verify.
Passwords are hashed via `.hashing` (kailash provides none). Sessions are
persisted so logout can invalidate them (a bare JWT cannot be revoked).

Security invariants honored here:
- password_hash never leaves the service (`_public_user` strips it);
- login failure is uniform whether the email is unknown or the password is wrong
  (no user-enumeration);
- no credential or token is ever logged (specs/accounts-identity.md);
- the JWT secret comes from `.env`; absent secret -> AuthNotConfigured, never a
  weak default.
"""

from __future__ import annotations

import logging
import re
import secrets
from datetime import datetime, timezone

import kailash

from .errors import (
    AuthNotConfigured,
    EmailAlreadyRegistered,
    InvalidCredentials,
    InvalidInput,
)
from .hashing import hash_password, verify_password

logger = logging.getLogger(__name__)

# Pragmatic email shape check (full RFC 5322 is not the validation we need —
# deliverability is proven by a confirmation email, a later feature).
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_DEFAULT_TOKEN_TTL = 86_400  # 24h
_MIN_JWT_SECRET_BYTES = 32  # RFC 7518 §3.2 floor for HS256

# A real, full-cost (600k-iter) hash verified against on the unknown-email login
# path so that path costs the SAME as a real verify — closing the timing oracle
# that a cheap/short dummy would open (user-enumeration via login latency).
# Computed once at import.
_DUMMY_HASH = hash_password(secrets.token_urlsafe(32))


def _normalize_email(email: str) -> str:
    if not isinstance(email, str):
        raise InvalidInput("email must be a string")
    normalized = email.strip().lower()
    if not _EMAIL_RE.match(normalized) or len(normalized) > 320:
        raise InvalidInput("invalid email address")
    return normalized


def _public_user(row: dict) -> dict:
    """Strip credential material before a user dict leaves the service."""
    return {
        "id": row["id"],
        "email": row["email"],
        "display_name": row.get("display_name"),
        "created_at": row.get("created_at"),
    }


def _is_unique_violation(exc: Exception) -> bool:
    msg = str(exc).lower()
    return "unique" in msg or "constraint" in msg or "duplicate" in msg


class AccountService:
    def __init__(
        self,
        dataflow: kailash.DataFlow,
        *,
        jwt_secret: str | None,
        token_ttl_secs: int = _DEFAULT_TOKEN_TTL,
    ) -> None:
        self._express = dataflow.express
        self._token_ttl = token_ttl_secs
        # Only build a JWT config for a secret that meets the HS256 length floor;
        # an absent OR too-short secret leaves _jwt None -> AuthNotConfigured at
        # login (fail closed, never sign with a brute-forceable key).
        usable_secret = bool(jwt_secret) and len(jwt_secret.encode("utf-8")) >= _MIN_JWT_SECRET_BYTES
        self._jwt = (
            kailash.JwtConfig(secret_key=jwt_secret, expiry_secs=token_ttl_secs, algorithm="HS256")
            if usable_secret
            else None
        )

    # --- sign-up / login ----------------------------------------------------

    def sign_up(self, email: str, password: str) -> dict:
        """Create a user + a default (all-off) consent record. Returns the public
        user (no password hash). Raises EmailAlreadyRegistered / InvalidInput."""
        email = _normalize_email(email)
        try:
            password_hash = hash_password(password)
        except ValueError as exc:  # weak/empty password -> domain error
            raise InvalidInput(str(exc)) from exc

        if self._find_by_email(email) is not None:
            raise EmailAlreadyRegistered(email)
        try:
            user = self._express.create("User", {"email": email, "password_hash": password_hash})
        except Exception as exc:  # unique constraint is the concurrency backstop
            if _is_unique_violation(exc):
                raise EmailAlreadyRegistered(email) from exc
            raise

        # Consent record with privacy-by-design defaults (all opt-ins OFF).
        self._express.create("ConsentState", {"user_id": user["id"]})
        logger.info("account.signup", extra={"user_id": user["id"]})
        return _public_user(user)

    def log_in(self, email: str, password: str) -> dict:
        """Verify credentials and issue a session. Returns {token, user}.
        Raises InvalidCredentials uniformly (unknown email OR wrong password)."""
        try:
            normalized = _normalize_email(email)
        except InvalidInput:
            raise InvalidCredentials() from None
        user = self._find_by_email(normalized)
        # Always run a FULL-cost verify (even on unknown email, against a real
        # 600k-iter dummy) so unknown-email and wrong-password take the same time
        # — no user-enumeration via login latency.
        stored = user["password_hash"] if user else _DUMMY_HASH
        if not verify_password(password, stored) or user is None:
            logger.info("account.login.failed")  # no email -> no enumeration in logs
            raise InvalidCredentials()

        token = self._issue_session(user)
        logger.info("account.login.ok", extra={"user_id": user["id"]})
        return {"token": token, "user": _public_user(user)}

    # --- sessions -----------------------------------------------------------

    def _issue_session(self, user: dict) -> str:
        if self._jwt is None:
            raise AuthNotConfigured()
        self._reap_expired_sessions()  # opportunistic cleanup, keeps table bounded
        claims = kailash.JwtClaims(sub=f"user:{user['id']}", role="consumer").to_dict()
        token = self._jwt.create_jwt(claims)
        expires_at = datetime.fromtimestamp(claims["exp"], tz=timezone.utc).isoformat()
        try:
            self._express.create(
                "Session", {"user_id": user["id"], "token": token, "expires_at": expires_at}
            )
        except Exception as exc:
            # HS256 is deterministic and iat/exp are second-granularity, so a repeat
            # login within the same second yields a byte-identical token. If the
            # unique-token row already exists, that session IS this token — return
            # it idempotently. Any other failure re-raises (never silently swallowed).
            if not (_is_unique_violation(exc) and self._session_rows(token)):
                raise
        return token

    def _reap_expired_sessions(self) -> int:
        """Delete Session rows past expiry; returns the count removed. Expired
        tokens are never explicitly logged out, so this keeps the table bounded."""
        now_iso = datetime.now(timezone.utc).isoformat()
        expired = self._express.list(
            "Session", filters=[kailash.FilterCondition("expires_at", "lt", now_iso)]
        )
        for row in expired:
            self._express.delete("Session", row["id"])
        return len(expired)

    def authenticate(self, token: str) -> dict | None:
        """Validate a session token: signature valid AND session not logged out.
        Returns the JWT claims dict, or None if invalid/expired/revoked."""
        if self._jwt is None or not token:
            return None
        try:
            claims = self._jwt.decode_jwt(token)
        except Exception:
            # Bad signature / expired is an EXPECTED, normal condition (not an
            # error) — log at DEBUG so it is observable, never log the token.
            logger.debug("account.authenticate.rejected_token")
            return None
        if not self._session_rows(token):
            return None  # logged out / unknown
        return claims

    def log_out(self, token: str) -> bool:
        """Invalidate a session (delete its row). Returns True if one was removed."""
        rows = self._session_rows(token)
        for row in rows:
            self._express.delete("Session", row["id"])
        return bool(rows)

    # --- consent ------------------------------------------------------------

    def get_consent(self, user_id: int) -> dict:
        rows = self._express.list(
            "ConsentState", filters=[kailash.FilterCondition("user_id", "eq", user_id)]
        )
        if not rows:
            # No consent row => nothing consented (privacy default). Same key
            # shape as a persisted row so callers see one stable structure.
            return {
                "id": None,
                "user_id": user_id,
                "training_opt_in": False,
                "body_data_consent": False,
                "marketing_opt_in": False,
                "created_at": None,
                "updated_at": None,
            }
        return rows[0]

    def set_consent(
        self,
        user_id: int,
        *,
        training_opt_in: bool | None = None,
        body_data_consent: bool | None = None,
        marketing_opt_in: bool | None = None,
    ) -> dict:
        """Update consent flags. Only provided flags change; others are untouched."""
        rows = self._express.list(
            "ConsentState", filters=[kailash.FilterCondition("user_id", "eq", user_id)]
        )
        updates: dict = {}
        if training_opt_in is not None:
            updates["training_opt_in"] = bool(training_opt_in)
        if body_data_consent is not None:
            updates["body_data_consent"] = bool(body_data_consent)
        if marketing_opt_in is not None:
            updates["marketing_opt_in"] = bool(marketing_opt_in)

        if not rows:
            self._express.create("ConsentState", {"user_id": user_id, **updates})
        elif updates:
            self._express.update("ConsentState", rows[0]["id"], updates)
        logger.info("account.consent.updated", extra={"user_id": user_id, "fields": list(updates)})
        return self.get_consent(user_id)

    # --- helpers ------------------------------------------------------------

    def _find_by_email(self, email: str) -> dict | None:
        rows = self._express.list(
            "User", filters=[kailash.FilterCondition("email", "eq", email)]
        )
        return rows[0] if rows else None

    def _session_rows(self, token: str) -> list[dict]:
        if not token:
            return []
        return self._express.list(
            "Session", filters=[kailash.FilterCondition("token", "eq", token)]
        )


def build_account_service(
    dataflow: kailash.DataFlow, *, settings=None, token_ttl_secs: int = _DEFAULT_TOKEN_TTL
) -> AccountService:
    """Construct an AccountService using `.env`-derived settings for the JWT secret."""
    if settings is None:
        from ..config import load_settings

        settings = load_settings()
    return AccountService(
        dataflow, jwt_secret=settings.jwt_secret, token_ttl_secs=token_ttl_secs
    )
