"""API-layer errors (specs/accounts-identity.md). Distinct from domain errors —
these are raised by the handler/auth layer, not the services."""

from __future__ import annotations


class ApiError(Exception):
    """Base class for API-layer errors."""


class AuthRequired(ApiError):
    """No valid session token was supplied for a protected handler."""


class ApiInvalidInput(ApiError):
    """A request payload could not be parsed into the shape a handler needs."""
