"""Tier-2 integration: FitService wires body profile + size chart through the fit
engine and persists FitRecommendation (specs/fit-sizing.md, W1-15).

NO mocking (rules/testing.md Tier 2). Real DataFlow; writes verified by read-back.
"""

from __future__ import annotations

import pytest

from fashionmaxxin.body import BodyProfileService
from fashionmaxxin.data import build_dataflow
from fashionmaxxin.fit import FitService
from fashionmaxxin.fit.types import (
    FitPoint,
    FitType,
    GarmentDimension,
    SizeChart,
    SizeOption,
)


def _chart() -> SizeChart:
    def opt(label, chest, waist):
        return SizeOption(
            label=label,
            dimensions={
                FitPoint.CHEST: GarmentDimension(FitPoint.CHEST, chest, chest + 5),
                FitPoint.WAIST: GarmentDimension(FitPoint.WAIST, waist, waist + 5),
            },
        )

    return SizeChart(
        brand="Uniqlo",
        fit_type=FitType.REGULAR,
        sizes=[opt("S", 88, 73), opt("M", 96, 81), opt("L", 104, 89)],
    )


@pytest.fixture
def df():
    d = build_dataflow("sqlite::memory:")
    yield d
    d.close()


@pytest.fixture
def fit(df):
    return FitService(df)


@pytest.fixture
def body(df):
    return BodyProfileService(df)


@pytest.mark.integration
def test_recommend_persists_and_reads_back(fit, body):
    body.create_or_update_from_self_report(user_id=1, height_cm=178, weight_kg=75)
    result = fit.recommend_fit(1, garment_ref="cat:123", size_chart=_chart())
    assert result["recommended_size"] in {"S", "M", "L"}
    assert result["body_profile_version"] == 1
    assert "id" in result  # persisted
    # Read-back through a separate query proves persistence.
    latest = fit.get_latest(1, "cat:123")
    assert latest is not None
    assert latest["recommended_size"] == result["recommended_size"]
    assert latest["body_profile_version"] == 1


@pytest.mark.integration
def test_recommendation_pins_current_profile_version(fit, body):
    body.create_or_update_from_self_report(user_id=2, height_cm=180, weight_kg=80)
    body.correct_measurement(user_id=2, point=FitPoint.WAIST, value_cm=82.0)  # version -> 2
    result = fit.recommend_fit(2, garment_ref="cat:9", size_chart=_chart())
    assert result["body_profile_version"] == 2


@pytest.mark.integration
def test_per_point_serialized_as_json(fit, body):
    body.create_or_update_from_self_report(user_id=3, height_cm=190, weight_kg=110)
    result = fit.recommend_fit(3, garment_ref="cat:1", size_chart=_chart())
    # A large body vs this chart yields per-point notes; each is a serializable dict.
    for pf in result["per_point"]:
        assert set(pf) == {"point", "verdict", "note"}
    # DataFlow JSON column returns a string on read; the service hydrates it back
    # into a per_point list (journal 0012).
    stored = fit.get_latest(3, "cat:1")
    assert isinstance(stored["per_point"], list)
    assert all(set(pf) == {"point", "verdict", "note"} for pf in stored["per_point"])


@pytest.mark.integration
def test_no_profile_returns_low_data_and_does_not_persist(fit):
    result = fit.recommend_fit(99, garment_ref="cat:1", size_chart=_chart())
    assert result["low_data"] is True
    assert result["recommended_size"] is None
    assert "id" not in result  # nothing pinned
    assert fit.list_for_user(99) == []


@pytest.mark.integration
def test_thin_chart_is_low_data_not_invented(fit, body):
    body.create_or_update_from_self_report(user_id=4, height_cm=175, weight_kg=70)
    # A chart whose only point the body doesn't share → engine returns low_data.
    empty_point_chart = SizeChart(brand="X", sizes=[SizeOption(label="M", dimensions={})])
    result = fit.recommend_fit(4, garment_ref="cat:2", size_chart=empty_point_chart)
    assert result["low_data"] is True
    assert result["recommended_size"] is None


@pytest.mark.integration
def test_garment_ref_required(fit, body):
    body.create_or_update_from_self_report(user_id=5, height_cm=175, weight_kg=70)
    with pytest.raises(ValueError):
        fit.recommend_fit(5, garment_ref="  ", size_chart=_chart())


@pytest.mark.integration
def test_recommendations_scoped_per_user(fit, body):
    body.create_or_update_from_self_report(user_id=6, height_cm=178, weight_kg=75)
    fit.recommend_fit(6, garment_ref="cat:1", size_chart=_chart())
    assert len(fit.list_for_user(6)) == 1
    assert fit.list_for_user(7) == []  # different user sees nothing
    assert fit.get_latest(7, "cat:1") is None
