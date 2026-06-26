"""Accounts domain — authentication, sessions, consent.

Implements specs/accounts-identity.md (W1-03 + W1-04). `AccountService` is the
auth logic (sign-up / login / session / consent) over DataFlow + kailash JWT;
the live Nexus HTTP exposure of these operations lands with the API surface in
W1-18 (the service is the consumer-agnostic core it will call).
"""

from __future__ import annotations

from .errors import (
    AccountError,
    AuthNotConfigured,
    EmailAlreadyRegistered,
    InvalidCredentials,
    InvalidInput,
)
from .hashing import hash_password, verify_password
from .service import AccountService, build_account_service

__all__ = [
    "AccountError",
    "AccountService",
    "AuthNotConfigured",
    "EmailAlreadyRegistered",
    "InvalidCredentials",
    "InvalidInput",
    "build_account_service",
    "hash_password",
    "verify_password",
]
