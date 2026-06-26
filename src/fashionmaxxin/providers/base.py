"""Provider abstraction interfaces. Implements specs/virtual-tryon.md §RenderProvider
and specs/body-profile.md §MeasurementProvider.

Real vendors (FASHN render; 3DLOOK/Bold Metrics measurement) are integrated
behind these Protocols and selected via `.env`. No vendor is called outside an
implementation of these interfaces.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable

from ..fit.types import FitPoint


class RenderProviderNotConfigured(RuntimeError):
    """Raised when a render is requested but no real RenderProvider key is set.

    The service layer surfaces this as an explicit "preview unavailable —
    configure a render provider" state. It does not return an image when no
    provider is configured.
    """


class MeasurementProviderNotConfigured(RuntimeError):
    """Raised when photo-measurement is requested but no vendor key is set.

    The self-report path remains available; callers fall back to it explicitly.
    """


@dataclass(frozen=True)
class RenderResult:
    image_ref: str
    confidence: float  # 0..1
    latency_ms: int
    provider: str


@runtime_checkable
class RenderProvider(Protocol):
    """Garment-on-person rendering (single garment per call, by category)."""

    name: str

    def render(self, *, person_image_ref: str, garment_input_ref: str, category: str) -> RenderResult:
        ...


@dataclass(frozen=True)
class MeasurementEstimate:
    measurements: dict[FitPoint, float] = field(default_factory=dict)  # cm
    confidence_per: dict[FitPoint, float] = field(default_factory=dict)  # 0..1
    provider: str = ""


@runtime_checkable
class MeasurementProvider(Protocol):
    """Body measurement acquisition (photos or self-report) → measurements."""

    name: str

    def estimate(self, *, photos: list | None = None, self_report: dict | None = None) -> MeasurementEstimate:
        ...
