"""Fit & sizing advisor — proportion-aware, per-point, confidence-first.

Implements: specs/fit-sizing.md, specs/body-profile.md (measurement set).
Pure domain logic — no external services, no DB. Invoked by the service layer.
"""

from .engine import recommend
from .types import (
    BodyProfile,
    FitPoint,
    FitPreference,
    FitRecommendation,
    FitType,
    GarmentDimension,
    Measurement,
    PointFit,
    SizeChart,
    SizeOption,
    Verdict,
)

__all__ = [
    "recommend",
    "BodyProfile",
    "FitPoint",
    "FitPreference",
    "FitRecommendation",
    "FitType",
    "GarmentDimension",
    "Measurement",
    "PointFit",
    "SizeChart",
    "SizeOption",
    "Verdict",
]
