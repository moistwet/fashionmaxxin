"""Provider abstractions — render (try-on) and measurement.

Real vendors are integrated behind these interfaces and selected via `.env`
(provider-abstraction is a day-one primitive). Until a real measurement key is
configured, SelfReportMeasurementProvider (REAL self-report → proportions
derivation) is the default. When no render key is configured the service layer
raises RenderProviderNotConfigured and surfaces an explicit "preview
unavailable" state — it does not return an image.
"""

from .base import (
    MeasurementEstimate,
    MeasurementProvider,
    MeasurementProviderNotConfigured,
    RenderProvider,
    RenderProviderNotConfigured,
    RenderResult,
)

__all__ = [
    "MeasurementEstimate",
    "MeasurementProvider",
    "MeasurementProviderNotConfigured",
    "RenderProvider",
    "RenderProviderNotConfigured",
    "RenderResult",
]
