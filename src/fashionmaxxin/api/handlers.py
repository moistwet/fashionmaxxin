"""API handler logic — the functions the Nexus app exposes across API/CLI/MCP
(specs/accounts-identity.md + all W1 specs; W1-18/19).

Each handler calls a REAL service (AccountService / BodyProfileService /
ClosetService / FitService) — there are no mock responses (rules/zero-tolerance.md).
Protected handlers resolve the caller's user from a session token via
AccountService.authenticate; the token is a handler parameter so the same auth
works identically across all three Nexus channels (API JSON body, CLI arg, MCP
structured input). Public handlers (health, signup, login) take no token.

Domain errors (InvalidCredentials, InvalidInput, *NotFound, …) propagate as their
typed exceptions; auth/parse failures raise the API-layer errors in `.errors`. No
password hash, token, or measurement value is ever returned or logged.
"""

from __future__ import annotations

import logging

import kailash

from ..accounts.service import AccountService
from ..body.service import BodyProfileService
from ..closet.service import ClosetService
from ..data import health_report
from ..fit.service import FitService
from ..privacy.service import PrivacyService
from ..fit.types import (
    FitPoint,
    FitPreference,
    FitType,
    GarmentDimension,
    SizeChart,
    SizeOption,
)
from .errors import ApiInvalidInput, AuthRequired

logger = logging.getLogger(__name__)


def _parse_enum(enum_cls, value, label):
    try:
        return enum_cls(value)
    except ValueError as exc:
        valid = [e.value for e in enum_cls]
        raise ApiInvalidInput(f"invalid {label} {value!r}; expected one of {valid}") from exc


def _parse_size_chart(payload: object) -> SizeChart:
    """Parse a request payload into a SizeChart. The chart is a client/KB-supplied
    input (the brand size-chart KB W1-29 is not built) — never fabricated here."""
    if not isinstance(payload, dict):
        raise ApiInvalidInput("size_chart must be an object")
    brand = payload.get("brand")
    if not isinstance(brand, str) or not brand.strip():
        raise ApiInvalidInput("size_chart.brand is required")
    fit_type = (
        _parse_enum(FitType, payload["fit_type"], "fit_type")
        if payload.get("fit_type")
        else FitType.UNKNOWN
    )
    sizes_in = payload.get("sizes")
    if not isinstance(sizes_in, list) or not sizes_in:
        raise ApiInvalidInput("size_chart.sizes must be a non-empty list")
    sizes: list[SizeOption] = []
    for s in sizes_in:
        if not isinstance(s, dict) or not s.get("label"):
            raise ApiInvalidInput("each size needs a label")
        dims: dict[FitPoint, GarmentDimension] = {}
        dims_in = s.get("dimensions") or {}
        if not isinstance(dims_in, dict):
            raise ApiInvalidInput("size_chart.sizes[].dimensions must be an object")
        for point_str, d in dims_in.items():
            point = _parse_enum(FitPoint, point_str, "dimension point")
            try:
                dims[point] = GarmentDimension(point, float(d["min_cm"]), float(d["max_cm"]))
            except (KeyError, TypeError, ValueError) as exc:
                raise ApiInvalidInput(
                    f"dimension {point_str!r} needs numeric min_cm and max_cm"
                ) from exc
        sizes.append(SizeOption(label=str(s["label"]), dimensions=dims))
    return SizeChart(brand=brand, fit_type=fit_type, sizes=sizes)


def _serialize_profile(profile, record: dict | None) -> dict:
    return {
        "source": profile.source,
        "overall_confidence": profile.overall_confidence,
        "version": (record or {}).get("version"),
        "height_cm": (record or {}).get("height_cm"),
        "weight_kg": (record or {}).get("weight_kg"),
        "usual_size": (record or {}).get("usual_size"),
        "measurements": {
            point.value: {
                "value_cm": m.value_cm,
                "confidence": m.confidence,
                "source": m.source,
            }
            for point, m in profile.measurements.items()
        },
    }


class ApiHandlers:
    """Holds the wired services and exposes one method per handler. Constructed by
    `build_app`; methods are registered on the NexusApp AND directly callable
    (so Tier-2 tests exercise them against real services without a live server)."""

    def __init__(self, dataflow: kailash.DataFlow, *, settings=None) -> None:
        if settings is None:
            from ..config import load_settings

            settings = load_settings()
        self._df = dataflow
        self._account = AccountService(dataflow, jwt_secret=settings.jwt_secret)
        self._body = BodyProfileService(dataflow)
        self._closet = ClosetService(dataflow)
        self._fit = FitService(dataflow, body_service=self._body)
        self._privacy = PrivacyService(dataflow)

    # --- auth ---------------------------------------------------------------

    def _require_user(self, token: str) -> int:
        claims = self._account.authenticate(token) if token else None
        sub = (claims or {}).get("sub", "")
        if not isinstance(sub, str) or not sub.startswith("user:"):
            raise AuthRequired("a valid session token is required")
        try:
            return int(sub.split(":", 1)[1])
        except (ValueError, IndexError) as exc:
            raise AuthRequired("malformed session token") from exc

    # --- public -------------------------------------------------------------

    def health(self) -> dict:
        return health_report(self._df)

    def signup(self, email: str, password: str) -> dict:
        return self._account.sign_up(email, password)

    def login(self, email: str, password: str) -> dict:
        return self._account.log_in(email, password)

    # --- session / consent --------------------------------------------------

    def logout(self, token: str) -> dict:
        # No user-resolution needed: logging out an already-invalid token is a no-op.
        return {"logged_out": self._account.log_out(token)}

    def get_consent(self, token: str) -> dict:
        return self._account.get_consent(self._require_user(token))

    def set_consent(
        self,
        token: str,
        training_opt_in: bool | None = None,
        body_data_consent: bool | None = None,
        marketing_opt_in: bool | None = None,
    ) -> dict:
        return self._account.set_consent(
            self._require_user(token),
            training_opt_in=training_opt_in,
            body_data_consent=body_data_consent,
            marketing_opt_in=marketing_opt_in,
        )

    # --- body profile -------------------------------------------------------

    def get_profile(self, token: str) -> dict:
        user_id = self._require_user(token)
        profile = self._body.get_profile(user_id)
        if profile is None:
            return {"exists": False, "measurements": {}}
        return {"exists": True, **_serialize_profile(profile, self._body.get_profile_record(user_id))}

    def update_profile(
        self, token: str, height_cm: float, weight_kg: float, usual_size: str | None = None
    ) -> dict:
        user_id = self._require_user(token)
        profile = self._body.create_or_update_from_self_report(
            user_id, height_cm=height_cm, weight_kg=weight_kg, usual_size=usual_size
        )
        return _serialize_profile(profile, self._body.get_profile_record(user_id))

    def correct_measurement(self, token: str, point: str, value_cm: float) -> dict:
        user_id = self._require_user(token)
        fp = _parse_enum(FitPoint, point, "point")
        profile = self._body.correct_measurement(user_id, point=fp, value_cm=value_cm)
        return _serialize_profile(profile, self._body.get_profile_record(user_id))

    # --- closet -------------------------------------------------------------

    def closet_add(
        self,
        token: str,
        category: str,
        color: str | None = None,
        brand: str | None = None,
        fabric: str | None = None,
        size_label: str | None = None,
        image_ref: str | None = None,
    ) -> dict:
        return self._closet.add_item(
            self._require_user(token),
            category=category,
            color=color,
            brand=brand,
            fabric=fabric,
            size_label=size_label,
            image_ref=image_ref,
        )

    def closet_list(
        self,
        token: str,
        category: str | None = None,
        color: str | None = None,
        brand: str | None = None,
        fabric: str | None = None,
        status: str | None = "active",
    ) -> dict:
        items = self._closet.list_items(
            self._require_user(token),
            category=category,
            color=color,
            brand=brand,
            fabric=fabric,
            status=status,
        )
        return {"items": items, "count": len(items)}

    def closet_get(self, token: str, item_id: int) -> dict:
        return self._closet.get_item(self._require_user(token), int(item_id))

    def closet_update(
        self,
        token: str,
        item_id: int,
        category: str | None = None,
        color: str | None = None,
        brand: str | None = None,
        fabric: str | None = None,
        size_label: str | None = None,
        image_ref: str | None = None,
    ) -> dict:
        user_id = self._require_user(token)
        changes = {
            k: v
            for k, v in {
                "category": category,
                "color": color,
                "brand": brand,
                "fabric": fabric,
                "size_label": size_label,
                "image_ref": image_ref,
            }.items()
            if v is not None
        }
        return self._closet.update_item(user_id, int(item_id), **changes)

    def closet_archive(self, token: str, item_id: int) -> dict:
        return self._closet.archive_item(self._require_user(token), int(item_id))

    def closet_delete(self, token: str, item_id: int) -> dict:
        return {"deleted": self._closet.delete_item(self._require_user(token), int(item_id))}

    # --- fit ----------------------------------------------------------------

    def fit_recommend(
        self,
        token: str,
        garment_ref: str,
        size_chart: dict,
        garment_source: str = "catalog",
        preference: str = "regular",
    ) -> dict:
        user_id = self._require_user(token)
        chart = _parse_size_chart(size_chart)
        pref = _parse_enum(FitPreference, preference, "preference")
        return self._fit.recommend_fit(
            user_id,
            garment_ref=garment_ref,
            size_chart=chart,
            garment_source=garment_source,
            preference=pref,
        )

    def fit_list(self, token: str) -> dict:
        recs = self._fit.list_for_user(self._require_user(token))
        return {"recommendations": recs, "count": len(recs)}

    # --- privacy / data rights ---------------------------------------------

    def privacy_export(self, token: str) -> dict:
        """Export everything stored about the caller (GDPR access right)."""
        return self._privacy.export_my_data(self._require_user(token))

    def privacy_delete_body_data(self, token: str) -> dict:
        """Delete all of the caller's body data immediately + irreversibly,
        cascading to fit recommendations and the render cache."""
        return {"deleted": self._privacy.delete_body_data(self._require_user(token))}
