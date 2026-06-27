"""Body-profile service. Implements specs/body-profile.md (W1-05 self-report,
W1-07 persistence wiring) on top of the W1-06 MeasurementProvider abstraction.

Responsibilities:
- Derive a measurement set from self-report (height/weight, optional usual size)
  via the configured MeasurementProvider, and persist it (BodyProfile +
  Measurement rows) through DataFlow.
- Let the user manually correct any measurement. A manual correction is
  AUTHORITATIVE over derived estimates (specs/body-profile.md acquisition path 3):
  it raises that measurement's confidence and SURVIVES a later self-report
  re-derivation.
- Read the profile back as an in-memory `fit.types.BodyProfile` so the fit engine
  (W1-14/15) can consume it.

Privacy-by-design (specs/body-profile.md privacy contract): raw measurement
values (height/weight/girths) are body data — they are persisted but NEVER
written to logs. Log lines carry only user_id, version, counts, and source.
Field-level encryption + cascade-delete are the W1-26 privacy shard; they are
intentionally not faked here.
"""

from __future__ import annotations

import logging

import kailash

from ..fit.types import BodyProfile, FitPoint, Measurement
from ..providers.base import MeasurementProvider
from ..providers.measurement_selfreport import SelfReportMeasurementProvider
from .errors import BodyProfileNotFound, InvalidMeasurementInput

logger = logging.getLogger(__name__)

# Plausible human ranges — reject obvious unit mistakes (e.g. height in inches,
# weight in pounds) before they pollute the profile (rules/security.md input
# validation). Bounds are generous; they catch transposition, not edge cases.
_HEIGHT_CM_MIN, _HEIGHT_CM_MAX = 50.0, 272.0  # 272 = tallest recorded human
_WEIGHT_KG_MIN, _WEIGHT_KG_MAX = 20.0, 500.0
_MEASUREMENT_CM_MIN, _MEASUREMENT_CM_MAX = 1.0, 300.0
_USUAL_SIZE_MAX_LEN = 64  # e.g. "Uniqlo M" / "32x34" — a label, not free text

# A user-entered measurement is the strongest self-report signal short of a
# tailor — authoritative over any derived estimate (specs/body-profile.md path 3).
_MANUAL_CONFIDENCE = 0.9
_SOURCE_SELF_REPORT = "self_report"
_SOURCE_MANUAL = "manual"


def _clean_usual_size(value: object) -> str | None:
    """Validate the optional usual-size label: a short string or None."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise InvalidMeasurementInput("usual_size must be a string")
    stripped = value.strip()
    if not stripped:
        return None
    if len(stripped) > _USUAL_SIZE_MAX_LEN:
        raise InvalidMeasurementInput(
            f"usual_size must be at most {_USUAL_SIZE_MAX_LEN} characters"
        )
    return stripped


def _require_in_range(name: str, value: float, lo: float, hi: float) -> float:
    try:
        v = float(value)
    except (TypeError, ValueError) as exc:
        raise InvalidMeasurementInput(f"{name} must be a number") from exc
    if v != v or v < lo or v > hi:  # v!=v catches NaN
        raise InvalidMeasurementInput(f"{name} must be between {lo:g} and {hi:g} (got {v:g})")
    return v


class BodyProfileService:
    def __init__(
        self,
        dataflow: kailash.DataFlow,
        *,
        provider: MeasurementProvider | None = None,
    ) -> None:
        self._express = dataflow.express
        # The MeasurementProvider is the only path to a vendor; default to the
        # always-available self-report derivation when none is injected.
        self._provider = provider or SelfReportMeasurementProvider()

    # --- self-report acquisition (W1-05) + persistence (W1-07) ---------------

    def create_or_update_from_self_report(
        self,
        user_id: int,
        *,
        height_cm: float,
        weight_kg: float,
        usual_size: str | None = None,
    ) -> BodyProfile:
        """Derive a measurement set from height/weight and persist it.

        Idempotent per user (BodyProfile is 1-1 with User). Re-running re-derives
        the self-report measurements but PRESERVES any manual corrections and
        bumps the profile version (so a pinned FitRecommendation can detect that
        the body it was computed against has changed).
        """
        height_cm = _require_in_range("height_cm", height_cm, _HEIGHT_CM_MIN, _HEIGHT_CM_MAX)
        weight_kg = _require_in_range("weight_kg", weight_kg, _WEIGHT_KG_MIN, _WEIGHT_KG_MAX)
        usual_size = _clean_usual_size(usual_size)

        estimate = self._provider.estimate(
            self_report={"height_cm": height_cm, "weight_kg": weight_kg}
        )

        record = self._profile_record(user_id)
        if record is None:
            record = self._express.create(
                "BodyProfile",
                {
                    "user_id": user_id,
                    "height_cm": height_cm,
                    "weight_kg": weight_kg,
                    "usual_size": usual_size,
                    "source": _SOURCE_SELF_REPORT,
                },
            )
            new_version = int(record.get("version", 1))
        else:
            new_version = int(record.get("version", 1)) + 1
            update_fields = {
                "height_cm": height_cm,
                "weight_kg": weight_kg,
                "source": _SOURCE_SELF_REPORT,
                "version": new_version,
            }
            # Preserve-on-omit: a re-derivation that doesn't re-supply usual_size
            # keeps the stored label, symmetric with manual-measurement preservation
            # (only overwrite when a new value is actually provided).
            if usual_size is not None:
                update_fields["usual_size"] = usual_size
            self._express.update("BodyProfile", record["id"], update_fields)

        profile_id = record["id"]
        existing = self._measurement_rows(profile_id)
        by_point = {row["point"]: row for row in existing}

        derived = 0
        for point, value_cm in estimate.measurements.items():
            point_str = point.value
            confidence = estimate.confidence_per.get(point, 0.4)
            prior = by_point.get(point_str)
            if prior is not None and prior.get("source") == _SOURCE_MANUAL:
                continue  # manual correction is authoritative — never overwrite
            fields = {
                "value_cm": float(value_cm),
                "confidence": float(confidence),
                "source": _SOURCE_SELF_REPORT,
            }
            if prior is None:
                self._express.create(
                    "Measurement", {"body_profile_id": profile_id, "point": point_str, **fields}
                )
            else:
                self._express.update("Measurement", prior["id"], fields)
            derived += 1

        logger.info(
            "body_profile.self_report",
            extra={
                "user_id": user_id,
                "version": new_version,
                "measurements_derived": derived,
                "source": _SOURCE_SELF_REPORT,
            },
        )
        return self.get_profile(user_id)  # type: ignore[return-value]

    # --- manual correction (W1-05) ------------------------------------------

    def correct_measurement(
        self, user_id: int, *, point: FitPoint, value_cm: float
    ) -> BodyProfile:
        """Manually set one measurement. Authoritative over estimates: source is
        marked 'manual', confidence is raised, and the value survives a later
        self-report re-derivation. Bumps the profile version."""
        if not isinstance(point, FitPoint):
            raise InvalidMeasurementInput(f"point must be a FitPoint (got {point!r})")
        value_cm = _require_in_range(
            "value_cm", value_cm, _MEASUREMENT_CM_MIN, _MEASUREMENT_CM_MAX
        )

        record = self._profile_record(user_id)
        if record is None:
            raise BodyProfileNotFound(
                f"no body profile for user {user_id}; create one from self-report first"
            )

        profile_id = record["id"]
        prior = next(
            (r for r in self._measurement_rows(profile_id) if r["point"] == point.value), None
        )
        fields = {
            "value_cm": value_cm,
            "confidence": _MANUAL_CONFIDENCE,
            "source": _SOURCE_MANUAL,
        }
        if prior is None:
            self._express.create(
                "Measurement", {"body_profile_id": profile_id, "point": point.value, **fields}
            )
        else:
            self._express.update("Measurement", prior["id"], fields)

        self._express.update(
            "BodyProfile", profile_id, {"version": int(record.get("version", 1)) + 1}
        )
        logger.info(
            "body_profile.manual_correction",
            extra={
                "user_id": user_id,
                "point": point.value,  # field NAME, not the body-data value
                "version": int(record.get("version", 1)) + 1,
            },
        )
        return self.get_profile(user_id)  # type: ignore[return-value]

    # --- read-back ----------------------------------------------------------

    def get_profile(self, user_id: int) -> BodyProfile | None:
        """Read the persisted profile back as an in-memory fit.types.BodyProfile
        (the shape the fit engine consumes), or None if the user has no profile."""
        record = self._profile_record(user_id)
        if record is None:
            return None
        measurements: dict[FitPoint, Measurement] = {}
        for row in self._measurement_rows(record["id"]):
            try:
                point = FitPoint(row["point"])
            except ValueError:
                # An unknown point string (e.g. a future schema's FitPoint) is
                # skipped rather than crashing the read — surfaced, not swallowed.
                logger.warning(
                    "body_profile.unknown_point",
                    extra={"user_id": user_id, "point": row["point"]},
                )
                continue
            measurements[point] = Measurement(
                point=point,
                value_cm=row["value_cm"],
                confidence=row["confidence"],
                source=row["source"],
            )
        return BodyProfile(measurements=measurements, source=record["source"])

    def get_profile_record(self, user_id: int) -> dict | None:
        """Return the raw BodyProfile row (version, height_cm, weight_kg,
        usual_size, source, timestamps) for callers that need the version to pin a
        FitRecommendation. Returns None when the user has no profile."""
        return self._profile_record(user_id)

    # --- helpers ------------------------------------------------------------

    def _profile_record(self, user_id: int) -> dict | None:
        rows = self._express.list(
            "BodyProfile", filters=[kailash.FilterCondition("user_id", "eq", user_id)]
        )
        return rows[0] if rows else None

    def _measurement_rows(self, profile_id: int) -> list[dict]:
        return self._express.list(
            "Measurement",
            filters=[kailash.FilterCondition("body_profile_id", "eq", profile_id)],
        )


def build_body_profile_service(
    dataflow: kailash.DataFlow, *, settings=None
) -> BodyProfileService:
    """Construct a BodyProfileService with the `.env`-selected MeasurementProvider
    (self-report by default)."""
    from ..providers.selection import select_measurement_provider

    return BodyProfileService(dataflow, provider=select_measurement_provider(settings))
