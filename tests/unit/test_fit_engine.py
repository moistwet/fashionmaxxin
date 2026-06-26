"""Tier-1 tests for the fit engine. Implements specs/fit-sizing.md.

Verifies proportion-aware per-point reasoning, the no-fabrication confidence
contract, fit-preference selection, and confidence scaling.
"""

from fashionmaxxin.fit import (
    BodyProfile,
    FitPoint,
    FitPreference,
    FitType,
    GarmentDimension,
    Measurement,
    SizeChart,
    SizeOption,
    Verdict,
    recommend,
)


def _size(label, **points):
    dims = {}
    for name, (lo, hi) in points.items():
        p = FitPoint[name.upper()]
        dims[p] = GarmentDimension(point=p, min_cm=lo, max_cm=hi)
    return SizeOption(label=label, dimensions=dims)


def _body(conf=0.7, **points):
    ms = {}
    for name, val in points.items():
        p = FitPoint[name.upper()]
        ms[p] = Measurement(point=p, value_cm=val, confidence=conf)
    return BodyProfile(measurements=ms)


CHART = SizeChart(
    brand="TestBrand",
    fit_type=FitType.REGULAR,
    sizes=[
        _size("S", chest=(88, 93), waist=(73, 78), hips=(88, 93), shoulder=(42, 44), sleeve=(60, 62)),
        _size("M", chest=(96, 101), waist=(81, 86), hips=(96, 101), shoulder=(45, 47), sleeve=(63, 65)),
        _size("L", chest=(104, 109), waist=(89, 94), hips=(104, 109), shoulder=(48, 50), sleeve=(66, 68)),
    ],
)


def test_proportion_aware_flags_long_arms():
    # broad shoulders, narrow waist, long arms — a single size number can't catch this.
    body = _body(chest=100, waist=76, hips=96, shoulder=48, sleeve=70, conf=0.7)
    rec = recommend(body, CHART, FitPreference.REGULAR)
    assert rec.recommended_size in {"S", "M", "L"}
    assert rec.confidence > 0
    sleeve_fit = next((pf for pf in rec.per_point if pf.point is FitPoint.SLEEVE), None)
    assert sleeve_fit is not None
    assert sleeve_fit.verdict is Verdict.SHORT
    assert "sleeves run short" in sleeve_fit.note


def test_no_fabrication_when_chart_has_no_overlap():
    body = _body(chest=100)  # only chest measured
    chart = SizeChart(brand="X", sizes=[_size("M", inseam=(78, 82))])  # only inseam dims
    rec = recommend(body, chart, FitPreference.REGULAR)
    assert rec.recommended_size is None
    assert rec.low_data is True
    assert rec.confidence == 0.0
    assert "compare to an item you own" in rec.rationale


def test_fit_preference_changes_recommended_size():
    body = _body(chest=96, waist=80, conf=0.6)
    chart = SizeChart(
        brand="P",
        fit_type=FitType.REGULAR,
        sizes=[_size("S", chest=(88, 93), waist=(73, 78)), _size("M", chest=(96, 101), waist=(81, 86))],
    )
    assert recommend(body, chart, FitPreference.FITTED).recommended_size == "S"
    assert recommend(body, chart, FitPreference.RELAXED).recommended_size == "M"


def test_confidence_scales_with_coverage_and_measurement_confidence():
    rich = _body(chest=98, waist=83, hips=98, shoulder=46, sleeve=64, conf=0.85)
    thin = _body(chest=98, conf=0.5)
    assert recommend(rich, CHART, FitPreference.REGULAR).confidence > recommend(
        thin, CHART, FitPreference.REGULAR
    ).confidence


def test_ideal_fit_recommends_clean_size():
    body = _body(chest=98, waist=83, hips=98, shoulder=46, sleeve=64, conf=0.8)
    rec = recommend(body, CHART, FitPreference.REGULAR)
    assert rec.recommended_size == "M"
    assert rec.per_point == []  # nothing off — all points ideal
