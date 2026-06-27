"""Tier-2 integration: BodyProfileService against a real DataFlow
(specs/body-profile.md, W1-05 self-report + W1-07 persistence wiring).

NO mocking (rules/testing.md Tier 2). Real persistence; every write verified by a
subsequent read-back through the service.
"""

from __future__ import annotations

import pytest

from fashionmaxxin.body import BodyProfileService
from fashionmaxxin.body.errors import BodyProfileNotFound, InvalidMeasurementInput
from fashionmaxxin.data import build_dataflow
from fashionmaxxin.fit.types import BodyProfile, FitPoint


@pytest.fixture
def svc():
    df = build_dataflow("sqlite::memory:")
    yield BodyProfileService(df)  # default self-report provider
    df.close()


# --- self-report create + persistence read-back -----------------------------

@pytest.mark.integration
def test_self_report_creates_profile_with_measurements(svc):
    profile = svc.create_or_update_from_self_report(user_id=1, height_cm=180, weight_kg=78)
    assert isinstance(profile, BodyProfile)
    assert profile.source == "self_report"
    # Length + girth proportions derived (specs/body-profile.md path 1).
    assert FitPoint.INSEAM in profile.measurements
    assert FitPoint.WAIST in profile.measurements
    assert profile.overall_confidence > 0.0


@pytest.mark.integration
def test_self_report_read_back_matches_write(svc):
    svc.create_or_update_from_self_report(user_id=7, height_cm=170, weight_kg=65)
    # Read-back through a SEPARATE call proves it persisted, not just returned.
    read = svc.get_profile(7)
    assert read is not None
    assert FitPoint.CHEST in read.measurements
    waist = read.measurements[FitPoint.WAIST]
    assert waist.value_cm > 0
    assert 0.0 < waist.confidence <= 1.0
    assert waist.source == "self_report"


@pytest.mark.integration
@pytest.mark.regression
def test_usual_size_preserved_on_rederivation_without_it(svc):
    # Reviewer LOW: a re-derivation that omits usual_size must NOT silently clear
    # the stored label (symmetric with manual-measurement preservation).
    svc.create_or_update_from_self_report(
        user_id=11, height_cm=175, weight_kg=70, usual_size="Uniqlo M"
    )
    assert svc.get_profile_record(11)["usual_size"] == "Uniqlo M"
    svc.create_or_update_from_self_report(user_id=11, height_cm=176, weight_kg=71)
    assert svc.get_profile_record(11)["usual_size"] == "Uniqlo M"  # preserved


@pytest.mark.integration
def test_usual_size_length_capped(svc):
    with pytest.raises(InvalidMeasurementInput):
        svc.create_or_update_from_self_report(
            user_id=12, height_cm=175, weight_kg=70, usual_size="x" * 65
        )


@pytest.mark.integration
def test_profile_record_exposes_version_for_pinning(svc):
    svc.create_or_update_from_self_report(user_id=3, height_cm=175, weight_kg=70)
    record = svc.get_profile_record(3)
    assert record["version"] == 1
    assert record["user_id"] == 3


@pytest.mark.integration
def test_get_profile_none_when_absent(svc):
    assert svc.get_profile(999) is None
    assert svc.get_profile_record(999) is None


# --- manual correction: authoritative, raises confidence --------------------

@pytest.mark.integration
def test_manual_correction_is_authoritative_and_high_confidence(svc):
    svc.create_or_update_from_self_report(user_id=2, height_cm=172, weight_kg=68)
    profile = svc.correct_measurement(user_id=2, point=FitPoint.WAIST, value_cm=84.0)
    waist = profile.measurements[FitPoint.WAIST]
    assert waist.value_cm == pytest.approx(84.0, abs=0.05)  # _REAL is f32
    assert waist.source == "manual"
    assert waist.confidence == pytest.approx(0.9, abs=0.05)


@pytest.mark.integration
def test_manual_correction_can_add_a_new_point(svc):
    svc.create_or_update_from_self_report(user_id=8, height_cm=168, weight_kg=60)
    # SHOULDER is a derived length point; correct it explicitly anyway.
    profile = svc.correct_measurement(user_id=8, point=FitPoint.SHOULDER, value_cm=44.0)
    assert profile.measurements[FitPoint.SHOULDER].source == "manual"


@pytest.mark.integration
def test_manual_correction_survives_self_report_rederivation(svc):
    svc.create_or_update_from_self_report(user_id=4, height_cm=178, weight_kg=80)
    svc.correct_measurement(user_id=4, point=FitPoint.WAIST, value_cm=90.0)
    # Re-run self-report with different inputs: derived points change, the manual
    # WAIST is preserved (specs/body-profile.md path 3 — manual is authoritative).
    profile = svc.create_or_update_from_self_report(user_id=4, height_cm=178, weight_kg=95)
    waist = profile.measurements[FitPoint.WAIST]
    assert waist.value_cm == pytest.approx(90.0, abs=0.05)
    assert waist.source == "manual"
    assert waist.confidence == pytest.approx(0.9, abs=0.05)
    # A non-corrected girth WAS re-derived against the new weight.
    assert profile.measurements[FitPoint.CHEST].source == "self_report"


# --- version bump -----------------------------------------------------------

@pytest.mark.integration
def test_version_bumps_on_update_and_correction(svc):
    svc.create_or_update_from_self_report(user_id=5, height_cm=180, weight_kg=75)
    assert svc.get_profile_record(5)["version"] == 1
    svc.create_or_update_from_self_report(user_id=5, height_cm=181, weight_kg=76)
    assert svc.get_profile_record(5)["version"] == 2
    svc.correct_measurement(user_id=5, point=FitPoint.HIPS, value_cm=98.0)
    assert svc.get_profile_record(5)["version"] == 3


# --- validation -------------------------------------------------------------

@pytest.mark.integration
@pytest.mark.parametrize("height,weight", [(20, 70), (300, 70), (175, 5), (175, 900)])
def test_self_report_rejects_out_of_range(svc, height, weight):
    with pytest.raises(InvalidMeasurementInput):
        svc.create_or_update_from_self_report(user_id=6, height_cm=height, weight_kg=weight)


@pytest.mark.integration
def test_correct_requires_existing_profile(svc):
    with pytest.raises(BodyProfileNotFound):
        svc.correct_measurement(user_id=123, point=FitPoint.WAIST, value_cm=80.0)


@pytest.mark.integration
def test_correct_rejects_out_of_range_value(svc):
    svc.create_or_update_from_self_report(user_id=9, height_cm=170, weight_kg=66)
    with pytest.raises(InvalidMeasurementInput):
        svc.correct_measurement(user_id=9, point=FitPoint.WAIST, value_cm=999.0)
