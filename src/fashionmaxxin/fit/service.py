"""Fit service — wires a user's body profile + a garment size chart through the
fit engine and persists the result. Implements specs/fit-sizing.md (W1-15 wiring;
the engine itself is W1-14 in `engine.py`).

The garment `SizeChart` is an INPUT: its source (the brand size-chart KB, W1-29, or
the catalog, W1-16/17) is not built yet, so callers supply the chart. This service
does NOT fabricate a chart — confidence-first means a thin/absent chart yields a
low-confidence recommendation, never an invented size (the engine enforces this).

Each persisted FitRecommendation pins `body_profile_version` so a later profile
change is detectable (specs/data-model.md). All access is scoped by user_id.
"""

from __future__ import annotations

import json
import logging
from typing import TYPE_CHECKING

import kailash

from .engine import recommend
from .types import FitPreference, FitRecommendation, SizeChart

if TYPE_CHECKING:  # avoid a body<->fit import cycle at module load (body imports fit.types)
    from ..body.service import BodyProfileService

logger = logging.getLogger(__name__)

_NO_PROFILE_RATIONALE = "Set up your body profile to get a size recommendation."


def _serialize_per_point(rec: FitRecommendation) -> list[dict]:
    return [
        {"point": pf.point.value, "verdict": pf.verdict.value, "note": pf.note}
        for pf in rec.per_point
    ]


class FitService:
    def __init__(
        self,
        dataflow: kailash.DataFlow,
        *,
        body_service: "BodyProfileService | None" = None,
    ) -> None:
        self._express = dataflow.express
        if body_service is None:
            from ..body.service import BodyProfileService  # lazy: breaks import cycle

            body_service = BodyProfileService(dataflow)
        self._body = body_service

    def recommend_fit(
        self,
        user_id: int,
        *,
        garment_ref: str,
        size_chart: SizeChart,
        garment_source: str = "catalog",
        preference: FitPreference = FitPreference.REGULAR,
        persist: bool = True,
    ) -> dict:
        """Recommend a size for `garment_ref` against the user's body profile.

        Returns a dict with the recommendation + `body_profile_version` (+ `id`
        when persisted). When the user has no body profile, returns a low_data
        recommendation guiding them to create one — and does NOT persist (there is
        no profile version to pin)."""
        if not isinstance(garment_ref, str) or not garment_ref.strip():
            raise ValueError("garment_ref is required")

        record = self._body.get_profile_record(user_id)
        profile = self._body.get_profile(user_id)

        if record is None or profile is None or not profile.measurements:
            rec = FitRecommendation(
                recommended_size=None,
                confidence=0.0,
                per_point=[],
                rationale=_NO_PROFILE_RATIONALE,
                fit_preference=preference,
                low_data=True,
            )
            result = self._as_dict(rec, garment_ref, garment_source, version=0)
            logger.info(
                "fit.recommend.no_profile",
                extra={"user_id": user_id, "garment_ref": garment_ref},
            )
            return result  # not persisted: no profile version to pin

        version = int(record.get("version", 1))
        rec = recommend(profile, size_chart, preference)
        result = self._as_dict(rec, garment_ref, garment_source, version=version)

        if persist:
            stored = self._express.create(
                "FitRecommendation",
                {
                    "user_id": user_id,
                    "body_profile_version": version,
                    "garment_ref": garment_ref,
                    "garment_source": garment_source,
                    "recommended_size": rec.recommended_size,
                    "confidence": rec.confidence,
                    "fit_preference": rec.fit_preference.value,
                    "low_data": rec.low_data,
                    "rationale": rec.rationale,
                    "per_point_json": _serialize_per_point(rec),
                },
            )
            result["id"] = stored["id"]

        logger.info(
            "fit.recommend.ok",
            extra={
                "user_id": user_id,
                "garment_ref": garment_ref,
                "body_profile_version": version,
                "has_size": rec.recommended_size is not None,
                "low_data": rec.low_data,
            },
        )
        return result

    def list_for_user(self, user_id: int) -> list[dict]:
        """All persisted fit recommendations for a user (newest first by id)."""
        rows = self._express.list(
            "FitRecommendation", filters=[kailash.FilterCondition("user_id", "eq", user_id)]
        )
        return [self._hydrate(r) for r in sorted(rows, key=lambda r: r["id"], reverse=True)]

    def get_latest(self, user_id: int, garment_ref: str) -> dict | None:
        """The most recent persisted recommendation for one garment, or None."""
        rows = self._express.list(
            "FitRecommendation",
            filters=[
                kailash.FilterCondition("user_id", "eq", user_id),
                kailash.FilterCondition("garment_ref", "eq", garment_ref),
            ],
        )
        return self._hydrate(max(rows, key=lambda r: r["id"])) if rows else None

    # --- helpers ------------------------------------------------------------

    @staticmethod
    def _hydrate(row: dict) -> dict:
        """Deserialize the stored per_point_json into a `per_point` list. DataFlow's
        JSON column accepts a list on write but returns the serialized STRING on
        read, so callers get a consistent list shape here (journal 0012)."""
        raw = row.get("per_point_json")
        if isinstance(raw, str):
            try:
                row["per_point"] = json.loads(raw)
            except (ValueError, TypeError):
                # Surface, never swallow: a corrupt JSON blob becomes an empty list
                # with the raw value retained under per_point_json for forensics.
                logger.warning("fit.per_point_json.unparseable", extra={"id": row.get("id")})
                row["per_point"] = []
        elif isinstance(raw, list):
            row["per_point"] = raw
        else:
            row["per_point"] = []
        return row

    @staticmethod
    def _as_dict(
        rec: FitRecommendation, garment_ref: str, garment_source: str, *, version: int
    ) -> dict:
        return {
            "garment_ref": garment_ref,
            "garment_source": garment_source,
            "body_profile_version": version,
            "recommended_size": rec.recommended_size,
            "confidence": rec.confidence,
            "fit_preference": rec.fit_preference.value,
            "low_data": rec.low_data,
            "rationale": rec.rationale,
            "per_point": _serialize_per_point(rec),
        }
