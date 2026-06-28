"""Tier-2 integration: PrivacyService data-rights against a real DataFlow
(specs/body-profile.md §privacy, W1-26).

NO mocking (rules/testing.md Tier 2). The erasure cascade is verified by reading
back that every body-derived row is gone while closet/consent survive.
"""

from __future__ import annotations

import pytest

from fashionmaxxin.body import BodyProfileService
from fashionmaxxin.closet import ClosetService
from fashionmaxxin.data import build_dataflow
from fashionmaxxin.fit import FitService
from fashionmaxxin.fit.types import FitPoint, FitType, GarmentDimension, SizeChart, SizeOption
from fashionmaxxin.privacy import PrivacyService


def _chart() -> SizeChart:
    return SizeChart(
        brand="Uniqlo",
        fit_type=FitType.REGULAR,
        sizes=[
            SizeOption(label="M", dimensions={
                FitPoint.CHEST: GarmentDimension(FitPoint.CHEST, 96, 101),
                FitPoint.WAIST: GarmentDimension(FitPoint.WAIST, 81, 86),
            })
        ],
    )


@pytest.fixture
def df():
    d = build_dataflow("sqlite::memory:")
    yield d
    d.close()


def _seed(df, user_id):
    body = BodyProfileService(df)
    closet = ClosetService(df)
    fit = FitService(df, body_service=body)
    body.create_or_update_from_self_report(user_id, height_cm=178, weight_kg=75)
    closet.add_item(user_id, category="top", brand="Uniqlo")
    fit.recommend_fit(user_id, garment_ref="cat:1", size_chart=_chart())
    return body, closet, fit


@pytest.mark.integration
def test_export_returns_all_user_data(df):
    body, _, _ = _seed(df, 1)
    export = PrivacyService(df).export_my_data(1)
    assert export["body_profile"] is not None
    assert len(export["measurements"]) > 0
    assert len(export["closet_items"]) == 1
    assert len(export["fit_recommendations"]) == 1


@pytest.mark.integration
def test_delete_body_data_cascades_and_is_irreversible(df):
    body, closet, fit = _seed(df, 1)
    counts = PrivacyService(df).delete_body_data(1)
    assert counts["body_profiles"] == 1
    assert counts["measurements"] > 0
    assert counts["fit_recommendations"] == 1
    # Read-back: body + derived gone; closet (owned content) survives.
    assert body.get_profile(1) is None
    assert fit.list_for_user(1) == []
    assert len(closet.list_items(1)) == 1  # closet is NOT body data


@pytest.mark.integration
def test_delete_only_targets_the_calling_user(df):
    _seed(df, 1)
    body2, _, fit2 = _seed(df, 2)
    PrivacyService(df).delete_body_data(1)
    # User 2's data is untouched.
    assert body2.get_profile(2) is not None
    assert len(fit2.list_for_user(2)) == 1


@pytest.mark.integration
def test_delete_on_empty_user_is_safe(df):
    counts = PrivacyService(df).delete_body_data(999)
    assert all(v == 0 for v in counts.values())
