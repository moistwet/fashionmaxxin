"""API surface — Nexus multi-channel (API + CLI + MCP) app exposing the W1
services (specs/accounts-identity.md + all W1 specs; W1-18/19).
"""

from __future__ import annotations

from .app import build_app
from .errors import ApiError, ApiInvalidInput, AuthRequired
from .handlers import ApiHandlers

__all__ = [
    "ApiError",
    "ApiHandlers",
    "ApiInvalidInput",
    "AuthRequired",
    "build_app",
]
