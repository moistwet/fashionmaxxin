"""Digital-closet domain — capture, CRUD, browse/filter for owned items.

Implements specs/digital-closet.md (W1-08). Auto-tagging (W1-09/10) writes the
tag_status/tag_confidence fields this service reads.
"""

from __future__ import annotations

from .errors import ClosetError, ClosetItemNotFound, InvalidClosetInput
from .service import CATEGORIES, ClosetService

__all__ = [
    "CATEGORIES",
    "ClosetError",
    "ClosetItemNotFound",
    "ClosetService",
    "InvalidClosetInput",
]
