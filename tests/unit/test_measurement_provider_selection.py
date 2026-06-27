"""Tier-1: MeasurementProvider selection from settings (specs/body-profile.md
§MeasurementProvider — "Implementations selected via config/`.env`")."""

import pytest

from fashionmaxxin.config import Settings
from fashionmaxxin.providers import (
    MeasurementProvider,
    MeasurementProviderNotConfigured,
    SelfReportMeasurementProvider,
    select_measurement_provider,
)


def _settings(measurement_provider=None, measurement_api_key=None) -> Settings:
    return Settings(
        database_url="sqlite::memory:",
        render_provider=None,
        render_api_key=None,
        measurement_provider=measurement_provider,
        measurement_api_key=measurement_api_key,
        affiliate_provider=None,
        affiliate_api_key=None,
        llm_model=None,
        jwt_secret=None,
    )


def test_default_is_self_report():
    prov = select_measurement_provider(_settings())
    assert isinstance(prov, SelfReportMeasurementProvider)
    assert isinstance(prov, MeasurementProvider)


@pytest.mark.parametrize("alias", ["self_report", "self-report", "SELF_REPORT", "  selfreport "])
def test_self_report_aliases(alias):
    assert isinstance(select_measurement_provider(_settings(alias)), SelfReportMeasurementProvider)


def test_photo_fails_closed_even_with_key():
    # No photo-measurement vendor is integrated; selecting it MUST fail closed
    # rather than fabricate measurements — even if a key happens to be set.
    with pytest.raises(MeasurementProviderNotConfigured, match="photo measurement is not configured"):
        select_measurement_provider(_settings("photo", measurement_api_key="x"))


def test_unknown_provider_raises_valueerror():
    with pytest.raises(ValueError, match="unknown MEASUREMENT_PROVIDER"):
        select_measurement_provider(_settings("3dlook"))
