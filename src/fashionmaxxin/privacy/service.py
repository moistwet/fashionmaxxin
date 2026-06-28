"""Privacy / data-rights service. Implements specs/body-profile.md §privacy (W1-26).

Two user data-rights, both scoped to the calling user:
- **view (access):** export everything stored about the user — body profile +
  measurements, body photos (refs), closet items, consent, fit recommendations.
- **delete (erasure):** remove all body data IMMEDIATELY and IRREVERSIBLY,
  cascading to every derived artifact — measurements, body photos, fit
  recommendations (computed from the body), and the render cache (derived from
  body photos). Consent + account survive a body-data erasure (account deletion
  is a separate, broader action).

The cascade is real (express deletes), not a soft flag. Counts are returned so the
caller can confirm what was removed. No measurement value is ever logged
(privacy-by-design); only user_id + per-entity counts.
"""

from __future__ import annotations

import logging

import kailash

logger = logging.getLogger(__name__)


def _rows(express, model: str, field: str, value) -> list[dict]:
    return express.list(model, filters=[kailash.FilterCondition(field, "eq", value)])


class PrivacyService:
    def __init__(self, dataflow: kailash.DataFlow) -> None:
        self._express = dataflow.express

    # --- access (view) ------------------------------------------------------

    def export_my_data(self, user_id: int) -> dict:
        """Return everything stored about the user (the GDPR access right). Photo
        entries are references only — the raw image is never inlined."""
        profile = _rows(self._express, "BodyProfile", "user_id", user_id)
        measurements: list[dict] = []
        for p in profile:
            measurements.extend(_rows(self._express, "Measurement", "body_profile_id", p["id"]))
        export = {
            "user_id": user_id,
            "body_profile": profile[0] if profile else None,
            "measurements": measurements,
            "body_photos": _rows(self._express, "BodyPhoto", "user_id", user_id),
            "closet_items": _rows(self._express, "ClosetItem", "user_id", user_id),
            "consent": (_rows(self._express, "ConsentState", "user_id", user_id) or [None])[0],
            "fit_recommendations": _rows(self._express, "FitRecommendation", "user_id", user_id),
        }
        logger.info(
            "privacy.export",
            extra={
                "user_id": user_id,
                "measurement_count": len(measurements),
                "closet_count": len(export["closet_items"]),
            },
        )
        return export

    # --- erasure (delete) ---------------------------------------------------

    def delete_body_data(self, user_id: int) -> dict:
        """Delete all body data + everything derived from it, immediately and
        irreversibly. Cascade order: measurements -> body profile -> body photos
        -> fit recommendations (body-derived) -> render results (cache derived from
        body photos). Returns per-entity deletion counts. Closet items, consent,
        and the account are NOT touched (body-data scope only)."""
        counts = {"measurements": 0, "body_profiles": 0, "body_photos": 0,
                  "fit_recommendations": 0, "render_results": 0}

        for p in _rows(self._express, "BodyProfile", "user_id", user_id):
            for m in _rows(self._express, "Measurement", "body_profile_id", p["id"]):
                self._express.delete("Measurement", m["id"])
                counts["measurements"] += 1
            self._express.delete("BodyProfile", p["id"])
            counts["body_profiles"] += 1

        for model, key in (
            ("BodyPhoto", "body_photos"),
            ("FitRecommendation", "fit_recommendations"),
            ("RenderResult", "render_results"),
        ):
            for row in _rows(self._express, model, "user_id", user_id):
                self._express.delete(model, row["id"])
                counts[key] += 1

        logger.info("privacy.delete_body_data", extra={"user_id": user_id, **counts})
        return counts
