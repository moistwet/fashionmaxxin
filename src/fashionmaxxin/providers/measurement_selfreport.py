"""Self-report measurement provider — REAL Level-0 derivation (no photos).

Derives a full proportion set from height + weight (and, when available, a
known-good-fitting brand+size that calibrates girths to that size's midpoints —
the strongest self-report signal). Length proportions come from height ratios;
girths from a height/weight estimate. Confidence is deliberately LOW–MEDIUM; the
photo-measurement path (specs/body-profile.md) supersedes this.

This is genuine product logic (specs/body-profile.md acquisition path 1), not a
stand-in — it satisfies the MeasurementProvider Protocol and is the default until
a photo-measurement vendor key is configured.
"""

from __future__ import annotations

from ..fit.types import BodyProfile, FitPoint, Measurement, SizeChart
from .base import MeasurementEstimate

# Length proportions as a fraction of standing height (population averages).
_HEIGHT_RATIO: dict[FitPoint, float] = {
    FitPoint.SHOULDER: 0.235,
    FitPoint.SLEEVE: 0.330,  # arm length
    FitPoint.TORSO: 0.275,  # nape-to-waist
    FitPoint.INSEAM: 0.450,  # leg length
    FitPoint.RISE: 0.160,
}
_LENGTH_CONF = 0.5
_GIRTH_CONF = 0.35
_REFERENCE_GIRTH_CONF = 0.6

_GIRTH_POINTS = (FitPoint.CHEST, FitPoint.WAIST, FitPoint.HIPS, FitPoint.THIGH, FitPoint.NECK)


def _girths_from_height_weight(height_cm: float, weight_kg: float) -> dict[FitPoint, float]:
    # Coarse circumference model calibrated to average build; LOW confidence.
    waist = 0.50 * weight_kg + 0.30 * height_cm - 6.0
    chest = waist + 12.0
    hips = waist + 6.0
    thigh = 0.57 * hips
    neck = 0.37 * chest + 2.0
    return {
        FitPoint.WAIST: waist,
        FitPoint.CHEST: chest,
        FitPoint.HIPS: hips,
        FitPoint.THIGH: thigh,
        FitPoint.NECK: neck,
    }


def _reference_girths(reference: tuple[SizeChart, str]) -> dict[FitPoint, float]:
    chart, label = reference
    size = next((s for s in chart.sizes if s.label == label), None)
    if size is None:
        return {}
    out: dict[FitPoint, float] = {}
    for point, dim in size.dimensions.items():
        if point in _GIRTH_POINTS:
            out[point] = (dim.min_cm + dim.max_cm) / 2.0
    return out


def estimate_measurements(
    height_cm: float,
    weight_kg: float,
    reference: tuple[SizeChart, str] | None = None,
) -> MeasurementEstimate:
    measurements: dict[FitPoint, float] = {}
    confidence: dict[FitPoint, float] = {}

    for point, ratio in _HEIGHT_RATIO.items():
        measurements[point] = round(height_cm * ratio, 1)
        confidence[point] = _LENGTH_CONF

    for point, value in _girths_from_height_weight(height_cm, weight_kg).items():
        measurements[point] = round(value, 1)
        confidence[point] = _GIRTH_CONF

    # A garment the user says fits is strong evidence — calibrate girths to it.
    if reference is not None:
        for point, value in _reference_girths(reference).items():
            measurements[point] = round(value, 1)
            confidence[point] = _REFERENCE_GIRTH_CONF

    return MeasurementEstimate(
        measurements=measurements,
        confidence_per=confidence,
        provider="self-report",
    )


def to_body_profile(estimate: MeasurementEstimate) -> BodyProfile:
    return BodyProfile(
        measurements={
            point: Measurement(
                point=point,
                value_cm=value,
                confidence=estimate.confidence_per.get(point, 0.4),
                source="self_report",
            )
            for point, value in estimate.measurements.items()
        },
        source="self_report",
    )


class SelfReportMeasurementProvider:
    name = "self-report"

    def estimate(self, *, photos: list | None = None, self_report: dict | None = None) -> MeasurementEstimate:
        sr = self_report or {}
        return estimate_measurements(
            height_cm=float(sr["height_cm"]),
            weight_kg=float(sr["weight_kg"]),
            reference=sr.get("reference"),
        )
