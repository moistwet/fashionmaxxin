"""Persistence layer (DataFlow). Implements specs/data-model.md.

All database access goes through the Kailash DataFlow framework — no raw SQL/ORM
(rules/framework-first.md). Build a wired DataFlow via `build_dataflow()`; the W1
model set is defined in `models.py`.
"""

from __future__ import annotations

from .db import (
    ALL_MODEL_NAMES,
    build_dataflow,
    health_report,
    normalize_db_url,
)
from .models import define_models

__all__ = [
    "ALL_MODEL_NAMES",
    "build_dataflow",
    "define_models",
    "health_report",
    "normalize_db_url",
]
