"""Privacy / data-rights domain (specs/body-profile.md §privacy, W1-26).

GDPR-style access (export) + erasure (delete body data, cascading to derived
fit recommendations and the render cache).
"""

from __future__ import annotations

from .service import PrivacyService

__all__ = ["PrivacyService"]
