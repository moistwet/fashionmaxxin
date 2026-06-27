"""Measurement-provider selection. Implements specs/body-profile.md
§MeasurementProvider ("Implementations selected via config/`.env`").

The acquisition path is chosen from `.env` (`MEASUREMENT_PROVIDER`), never
hardcoded at a call site. Self-report is the always-available default (a real
height/weight → proportion derivation, not a stand-in). The photo path fails
CLOSED until a real vendor is provisioned — it never fabricates measurements
(rules/zero-tolerance.md Rule 2; specs/body-profile.md confidence contract).
"""

from __future__ import annotations

from ..config import Settings, load_settings
from .base import MeasurementProvider, MeasurementProviderNotConfigured
from .measurement_selfreport import SelfReportMeasurementProvider

_SELF_REPORT_ALIASES = frozenset({"self_report", "self-report", "selfreport"})
_PHOTO_ALIASES = frozenset({"photo", "photo_estimated", "photo-estimated"})


def select_measurement_provider(settings: Settings | None = None) -> MeasurementProvider:
    """Return the configured MeasurementProvider.

    Defaults to self-report when `MEASUREMENT_PROVIDER` is unset. The photo path
    raises MeasurementProviderNotConfigured: no photo-measurement vendor is
    integrated yet (specs/body-profile.md acquisition path 2), and fabricating
    measurements would violate the confidence contract. When a vendor is added it
    is constructed HERE, behind the MeasurementProvider interface — the only place
    a vendor is selected.
    """
    if settings is None:
        settings = load_settings()
    choice = (settings.measurement_provider or "self_report").strip().lower()

    if choice in _SELF_REPORT_ALIASES:
        return SelfReportMeasurementProvider()
    if choice in _PHOTO_ALIASES:
        raise MeasurementProviderNotConfigured(
            "photo measurement is not configured — no vendor is integrated yet; "
            "use the self-report path (MEASUREMENT_PROVIDER=self_report)"
        )
    raise ValueError(
        f"unknown MEASUREMENT_PROVIDER {choice!r}; "
        "expected 'self_report' or 'photo'"
    )
