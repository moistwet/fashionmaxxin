"""Fit & sizing advisor — proportion-aware, per-point, confidence-first.

Implements: specs/fit-sizing.md, specs/body-profile.md (measurement set).
`engine.recommend` + `types` are pure domain logic (no external services, no DB);
`FitService` is the wiring layer that pulls the body profile, runs the engine, and
persists FitRecommendation via DataFlow.
"""

from .engine import recommend
from .service import FitService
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
    "FitService",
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
