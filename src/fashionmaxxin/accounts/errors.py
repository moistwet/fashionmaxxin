"""Typed errors for the accounts domain. Implements specs/accounts-identity.md.

Distinct types let the API layer map each to the right status/message without
parsing strings, and keep auth failures uniform (no user-enumeration leak).
"""

from __future__ import annotations


class AccountError(Exception):
    """Base class for all accounts-domain errors."""


class EmailAlreadyRegistered(AccountError):
    def __init__(self, email: str) -> None:
        # NOTE: stores email for the caller; never logged (security discipline).
        self.email = email
        super().__init__("email already registered")


class InvalidCredentials(AccountError):
    """Wrong email OR wrong password — deliberately indistinguishable so the
    error cannot be used to enumerate which emails are registered."""

    def __init__(self) -> None:
        super().__init__("invalid email or password")


class InvalidInput(AccountError):
    """Malformed email or a password failing the strength policy."""


class AuthNotConfigured(AccountError):
    """No usable JWT signing secret — refuse to issue tokens rather than sign
    with a weak/absent secret (absent, or below the HS256 32-byte floor)."""

    def __init__(self) -> None:
        super().__init__(
            "auth is not configured: set JWT_SECRET_KEY in .env "
            "(at least 32 bytes for HS256)"
        )
