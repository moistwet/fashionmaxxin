"""Fit domain types. Implements specs/fit-sizing.md + specs/body-profile.md.

The profile captures PROPORTIONS (torso length, arm span/sleeve, leg length,
etc.), not just height/weight — this is what lets the engine reason about cut.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class FitPoint(str, Enum):
    """The proportion set the fit engine compares (specs/body-profile.md)."""

    CHEST = "chest"
    WAIST = "waist"
    HIPS = "hips"
    SHOULDER = "shoulder"  # shoulder width
    SLEEVE = "sleeve"  # arm span / sleeve length
    TORSO = "torso"  # torso length
    INSEAM = "inseam"  # leg length
    THIGH = "thigh"
    RISE = "rise"
    NECK = "neck"


# Length points: body longer than the garment's range => runs SHORT (a cut issue
# a single size number can never catch). Girth points: body larger => runs TIGHT.
LENGTH_POINTS = frozenset({FitPoint.SLEEVE, FitPoint.TORSO, FitPoint.INSEAM, FitPoint.RISE})
GIRTH_POINTS = frozenset(
    {FitPoint.CHEST, FitPoint.WAIST, FitPoint.HIPS, FitPoint.SHOULDER, FitPoint.THIGH, FitPoint.NECK}
)

# Canonical coverage target for confidence scaling (how complete the comparison is).
COVERAGE_TARGET = 8


class FitType(str, Enum):
    """Garment cut / fit type (drives expectation + per-point phrasing)."""

    SLIM = "slim"
    REGULAR = "regular"
    RELAXED = "relaxed"
    OVERSIZED = "oversized"
    UNKNOWN = "unknown"


class FitPreference(str, Enum):
    """User's stated preference; biases size selection."""

    FITTED = "fitted"
    REGULAR = "regular"
    RELAXED = "relaxed"


@dataclass(frozen=True)
class Measurement:
    point: FitPoint
    value_cm: float
    confidence: float = 0.5  # 0..1
    source: str = "self_report"  # self_report | photo_estimated | manual


@dataclass
class BodyProfile:
    measurements: dict[FitPoint, Measurement] = field(default_factory=dict)
    source: str = "self_report"

    @property
    def overall_confidence(self) -> float:
        if not self.measurements:
            return 0.0
        return sum(m.confidence for m in self.measurements.values()) / len(self.measurements)


@dataclass(frozen=True)
class GarmentDimension:
    """The body measurement RANGE a size is designed to fit at one point."""

    point: FitPoint
    min_cm: float
    max_cm: float


@dataclass
class SizeOption:
    label: str  # e.g. "M"
    dimensions: dict[FitPoint, GarmentDimension] = field(default_factory=dict)


@dataclass
class SizeChart:
    brand: str
    fit_type: FitType = FitType.UNKNOWN
    sizes: list[SizeOption] = field(default_factory=list)  # ordered small -> large


class Verdict(str, Enum):
    TIGHT = "tight"
    SNUG = "snug"
    IDEAL = "ideal"
    RELAXED = "relaxed"
    LOOSE = "loose"
    SHORT = "short"  # length: garment shorter than body
    LONG = "long"  # length: garment longer than body


@dataclass(frozen=True)
class PointFit:
    point: FitPoint
    verdict: Verdict
    note: str


@dataclass
class FitRecommendation:
    recommended_size: str | None
    confidence: float  # 0..1
    per_point: list[PointFit]
    rationale: str
    fit_preference: FitPreference = FitPreference.REGULAR
    low_data: bool = False  # True when garment data was too thin to be confident
