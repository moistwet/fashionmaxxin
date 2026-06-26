"""Fit recommendation engine. Implements specs/fit-sizing.md.

Compares EACH body proportion (chest, waist, hips, shoulder, sleeve/arm span,
torso length, inseam/leg length, thigh, rise, neck) against the garment's
corresponding dimension, accounts for cut/fit type, honors the user's fit
preference, and is confidence-first — it never invents a size when garment
data is thin (it returns low confidence + a fallback rationale instead).
"""

from __future__ import annotations

from .types import (
    COVERAGE_TARGET,
    LENGTH_POINTS,
    BodyProfile,
    FitPoint,
    FitPreference,
    FitRecommendation,
    FitType,
    GarmentDimension,
    PointFit,
    SizeChart,
    SizeOption,
    Verdict,
)

# Penalty per verdict, weighted by the user's fit preference. Higher = worse.
_PENALTY: dict[FitPreference, dict[Verdict, float]] = {
    FitPreference.FITTED: {
        Verdict.IDEAL: 0.0, Verdict.SNUG: 0.3, Verdict.TIGHT: 2.2,
        Verdict.RELAXED: 1.3, Verdict.LOOSE: 2.6, Verdict.SHORT: 2.2, Verdict.LONG: 0.8,
    },
    FitPreference.REGULAR: {
        Verdict.IDEAL: 0.0, Verdict.SNUG: 0.6, Verdict.TIGHT: 1.9,
        Verdict.RELAXED: 0.6, Verdict.LOOSE: 1.9, Verdict.SHORT: 2.1, Verdict.LONG: 1.0,
    },
    FitPreference.RELAXED: {
        Verdict.IDEAL: 0.0, Verdict.SNUG: 1.3, Verdict.TIGHT: 2.6,
        Verdict.RELAXED: 0.3, Verdict.LOOSE: 0.8, Verdict.SHORT: 2.1, Verdict.LONG: 0.6,
    },
}

# cm beyond the size's range before "snug"->"tight" / "relaxed"->"loose".
_GIRTH_HARD_GAP = 4.0

_NOTE = {
    FitPoint.CHEST: {Verdict.TIGHT: "tight across the chest", Verdict.SNUG: "snug across the chest",
                     Verdict.RELAXED: "relaxed through the chest", Verdict.LOOSE: "loose through the chest"},
    FitPoint.WAIST: {Verdict.TIGHT: "tight at the waist", Verdict.SNUG: "snug at the waist",
                     Verdict.RELAXED: "relaxed through the waist", Verdict.LOOSE: "loose at the waist"},
    FitPoint.HIPS: {Verdict.TIGHT: "tight across the hips", Verdict.SNUG: "snug across the hips",
                    Verdict.RELAXED: "relaxed through the hips", Verdict.LOOSE: "loose across the hips"},
    FitPoint.SHOULDER: {Verdict.TIGHT: "tight across the shoulders", Verdict.SNUG: "snug across the shoulders",
                        Verdict.RELAXED: "relaxed across the shoulders", Verdict.LOOSE: "shoulders sit wide"},
    FitPoint.THIGH: {Verdict.TIGHT: "tight in the thigh", Verdict.SNUG: "snug in the thigh",
                     Verdict.RELAXED: "relaxed in the thigh", Verdict.LOOSE: "loose in the thigh"},
    FitPoint.NECK: {Verdict.TIGHT: "tight at the neck", Verdict.SNUG: "snug at the neck",
                    Verdict.RELAXED: "relaxed at the neck", Verdict.LOOSE: "loose at the neck"},
    FitPoint.SLEEVE: {Verdict.SHORT: "sleeves run short for your arm length",
                      Verdict.LONG: "sleeves run long for your arm length"},
    FitPoint.INSEAM: {Verdict.SHORT: "legs run short for your inseam",
                      Verdict.LONG: "legs run long for your inseam"},
    FitPoint.TORSO: {Verdict.SHORT: "body runs short for your torso length",
                     Verdict.LONG: "body runs long for your torso length"},
    FitPoint.RISE: {Verdict.SHORT: "rise sits low for you", Verdict.LONG: "rise sits high for you"},
}


def _girth_verdict(body_cm: float, dim: GarmentDimension) -> tuple[Verdict, float]:
    if body_cm > dim.max_cm:
        gap = body_cm - dim.max_cm
        return (Verdict.TIGHT if gap > _GIRTH_HARD_GAP else Verdict.SNUG, gap)
    if body_cm < dim.min_cm:
        gap = dim.min_cm - body_cm
        return (Verdict.LOOSE if gap > _GIRTH_HARD_GAP else Verdict.RELAXED, gap)
    return (Verdict.IDEAL, 0.0)


def _length_verdict(body_cm: float, dim: GarmentDimension) -> tuple[Verdict, float]:
    if body_cm > dim.max_cm:
        return (Verdict.SHORT, body_cm - dim.max_cm)
    if body_cm < dim.min_cm:
        return (Verdict.LONG, dim.min_cm - body_cm)
    return (Verdict.IDEAL, 0.0)


def _note_for(point: FitPoint, verdict: Verdict) -> str:
    if verdict is Verdict.IDEAL:
        return f"{point.value}: fits well"
    return _NOTE.get(point, {}).get(verdict, f"{point.value}: {verdict.value}")


def _evaluate_size(
    body: BodyProfile, size: SizeOption, preference: FitPreference
) -> tuple[float, int, list[PointFit]]:
    """Return (total_penalty, matched_points, per_point_fits) for one size."""
    penalty = 0.0
    matched = 0
    fits: list[PointFit] = []
    for point, dim in size.dimensions.items():
        m = body.measurements.get(point)
        if m is None:
            continue
        matched += 1
        if point in LENGTH_POINTS:
            verdict, gap = _length_verdict(m.value_cm, dim)
        else:
            verdict, gap = _girth_verdict(m.value_cm, dim)
        base = _PENALTY[preference][verdict]
        penalty += base * (1.0 + gap * 0.12)
        if verdict is not Verdict.IDEAL:
            fits.append(PointFit(point=point, verdict=verdict, note=_note_for(point, verdict)))
    return penalty, matched, fits


def recommend(
    body: BodyProfile,
    chart: SizeChart,
    preference: FitPreference = FitPreference.REGULAR,
) -> FitRecommendation:
    """Recommend a size with per-point fit notes and a confidence.

    Confidence-first: when the chart shares no usable points with the body
    profile, returns recommended_size=None + low_data=True + a fallback rationale
    rather than inventing a size (specs/fit-sizing.md confidence contract).
    """
    usable = [s for s in chart.sizes if any(p in body.measurements for p in s.dimensions)]
    if not body.measurements or not usable:
        return FitRecommendation(
            recommended_size=None,
            confidence=0.0,
            per_point=[],
            rationale=(
                f"No usable size data for {chart.brand} at your measured points — "
                "compare to an item you own that fits."
            ),
            fit_preference=preference,
            low_data=True,
        )

    scored = [(size, *_evaluate_size(body, size, preference)) for size in usable]
    # Best = lowest penalty; tie-break toward more matched points.
    best_size, best_penalty, best_matched, best_fits = min(
        scored, key=lambda t: (t[1], -t[2])
    )

    coverage = min(1.0, best_matched / COVERAGE_TARGET)
    avg_conf = (
        sum(body.measurements[p].confidence for p in body.measurements) / len(body.measurements)
    )
    chart_bonus = 0.05 if chart.fit_type is not FitType.UNKNOWN else 0.0
    confidence = max(0.0, min(1.0, avg_conf * coverage + chart_bonus))
    low_data = best_matched < 3 or confidence < 0.35

    cut = "" if chart.fit_type is FitType.UNKNOWN else f" ({chart.fit_type.value} cut)"
    if best_fits:
        summary = "; ".join(f.note for f in best_fits)
    else:
        summary = "fits well across all measured points"
    rationale = (
        f"{chart.brand} size {best_size.label}{cut} — {summary}. "
        f"Based on {best_matched} of your proportions; confidence {confidence:.0%}."
    )
    return FitRecommendation(
        recommended_size=best_size.label,
        confidence=confidence,
        per_point=best_fits,
        rationale=rationale,
        fit_preference=preference,
        low_data=low_data,
    )
