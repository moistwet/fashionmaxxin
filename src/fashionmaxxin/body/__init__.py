"""Body-profile domain — measurements, self-report acquisition, persistence.

Implements specs/body-profile.md. The MeasurementProvider abstraction lives in
`..providers`; this package owns the service + persistence wiring.
"""

from __future__ import annotations

from .errors import BodyProfileError, BodyProfileNotFound, InvalidMeasurementInput
from .service import BodyProfileService, build_body_profile_service

__all__ = [
    "BodyProfileError",
    "BodyProfileNotFound",
    "BodyProfileService",
    "InvalidMeasurementInput",
    "build_body_profile_service",
]
