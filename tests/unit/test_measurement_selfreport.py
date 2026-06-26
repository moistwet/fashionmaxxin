"""Tier-1 tests for the self-report measurement provider.
Implements specs/body-profile.md acquisition path 1.
"""

from fashionmaxxin.fit import (
    FitPoint,
    FitPreference,
    FitType,
    GarmentDimension,
    SizeChart,
    SizeOption,
    recommend,
)
from fashionmaxxin.providers.base import MeasurementProvider
from fashionmaxxin.providers.measurement_selfreport import (
    SelfReportMeasurementProvider,
    estimate_measurements,
    to_body_profile,
)


def test_length_proportions_from_height():
    est = estimate_measurements(height_cm=180, weight_kg=75)
    assert 78 < est.measurements[FitPoint.INSEAM] < 84  # ~0.45 * 180
    assert est.measurements[FitPoint.SLEEVE] == round(180 * 0.330, 1)
    assert est.confidence_per[FitPoint.INSEAM] == 0.5


def test_girths_present_at_low_confidence():
    est = estimate_measurements(height_cm=175, weight_kg=75)
    assert FitPoint.WAIST in est.measurements and FitPoint.CHEST in est.measurements
    assert est.confidence_per[FitPoint.WAIST] <= 0.4  # self-report girths are low-confidence


def test_reference_size_calibrates_girths_to_midpoint():
    chart = SizeChart(
        brand="Uniqlo",
        sizes=[
            SizeOption(
                label="M",
                dimensions={
                    FitPoint.CHEST: GarmentDimension(FitPoint.CHEST, 96, 101),
                    FitPoint.WAIST: GarmentDimension(FitPoint.WAIST, 81, 86),
                },
            )
        ],
    )
    est = estimate_measurements(height_cm=175, weight_kg=75, reference=(chart, "M"))
    assert abs(est.measurements[FitPoint.WAIST] - 83.5) < 0.6  # midpoint of 81–86
    assert est.confidence_per[FitPoint.WAIST] >= 0.6  # a fitting garment is strong evidence


def test_provider_satisfies_protocol_and_runs_end_to_end():
    prov = SelfReportMeasurementProvider()
    assert isinstance(prov, MeasurementProvider)
    est = prov.estimate(self_report={"height_cm": 178, "weight_kg": 74})
    profile = to_body_profile(est)
    chart = SizeChart(
        brand="B",
        fit_type=FitType.REGULAR,
        sizes=[
            SizeOption(
                label="M",
                dimensions={
                    FitPoint.CHEST: GarmentDimension(FitPoint.CHEST, 96, 101),
                    FitPoint.WAIST: GarmentDimension(FitPoint.WAIST, 81, 86),
                },
            )
        ],
    )
    rec = recommend(profile, chart, FitPreference.REGULAR)
    assert rec.recommended_size == "M"
