"""Digital-closet service. Implements specs/digital-closet.md (W1-08 intake + CRUD).

Low-friction intake + browse/filter over the user's owned clothes, persisted
through DataFlow (express-only; no raw SQL). Auto-tagging (W1-09/10) is a separate
shard — items added here carry tag_status "confirmed" (user-entered) by default;
the auto-tag path later writes "pending"/"low_confidence" + a confidence so the UI
can prompt one-tap confirmation (specs/digital-closet.md auto-tag contract).

Every operation is scoped to the owning user_id: an item id belonging to another
user is indistinguishable from a missing item (ClosetItemNotFound) — a closet is
private. Cascade of deletes to derived try-on cache lands with try-on (W1-13) and
the privacy shard (W1-26); there is no try-on cache yet to cascade to.
"""

from __future__ import annotations

import logging

import kailash

from .errors import ClosetItemNotFound, InvalidClosetInput

logger = logging.getLogger(__name__)

# Allowed item categories (specs/digital-closet.md ClosetItem.category).
CATEGORIES = frozenset(
    {"top", "bottom", "dress", "outerwear", "shoes", "accessory"}
)
# Lifecycle statuses. listed_for_resale is set by the W3 resale flow, not here.
_STATUS_ACTIVE = "active"
_STATUS_ARCHIVED = "archived"
_TAG_CONFIRMED = "confirmed"
# Auto-tag lifecycle (specs/digital-closet.md auto-tag contract). The W1-09/10
# auto-tag path writes pending/low_confidence; manual entry is confirmed.
TAG_STATUSES = frozenset({"pending", "confirmed", "low_confidence"})

# Attributes a user may set/edit on an item (excludes id/user_id/timestamps).
_EDITABLE_TEXT = ("color", "brand", "fabric", "size_label", "image_ref")


def _clean_str(value: object) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise InvalidClosetInput(f"expected a string, got {type(value).__name__}")
    stripped = value.strip()
    return stripped or None


def _validate_category(category: object) -> str:
    cat = _clean_str(category)
    if cat is None:
        raise InvalidClosetInput("category is required")
    cat = cat.lower()
    if cat not in CATEGORIES:
        raise InvalidClosetInput(
            f"unknown category {cat!r}; expected one of {sorted(CATEGORIES)}"
        )
    return cat


def _validate_tag_status(value: object) -> str:
    if not isinstance(value, str) or value not in TAG_STATUSES:
        raise InvalidClosetInput(
            f"tag_status must be one of {sorted(TAG_STATUSES)} (got {value!r})"
        )
    return value


def _validate_confidence(value: object) -> float:
    try:
        c = float(value)
    except (TypeError, ValueError) as exc:
        raise InvalidClosetInput("tag_confidence must be a number") from exc
    if c != c or c < 0.0 or c > 1.0:  # c!=c catches NaN
        raise InvalidClosetInput(f"tag_confidence must be in 0..1 (got {c:g})")
    return c


class ClosetService:
    def __init__(self, dataflow: kailash.DataFlow) -> None:
        self._express = dataflow.express

    # --- intake -------------------------------------------------------------

    def add_item(
        self,
        user_id: int,
        *,
        category: str,
        color: str | None = None,
        brand: str | None = None,
        fabric: str | None = None,
        size_label: str | None = None,
        image_ref: str | None = None,
        tag_confidence: float = 0.0,
        tag_status: str = _TAG_CONFIRMED,
    ) -> dict:
        """Add one owned item. Manual entry defaults to tag_status='confirmed';
        the auto-tag path (W1-09/10) overrides tag_status/tag_confidence."""
        fields = {
            "user_id": user_id,
            "category": _validate_category(category),
            "color": _clean_str(color),
            "brand": _clean_str(brand),
            "fabric": _clean_str(fabric),
            "size_label": _clean_str(size_label),
            "image_ref": _clean_str(image_ref),
            "tag_confidence": _validate_confidence(tag_confidence),
            "tag_status": _validate_tag_status(tag_status),
            "status": _STATUS_ACTIVE,
        }
        item = self._express.create("ClosetItem", fields)
        logger.info(
            "closet.item.added",
            extra={"user_id": user_id, "item_id": item["id"], "category": fields["category"]},
        )
        return item

    # --- read / browse ------------------------------------------------------

    def get_item(self, user_id: int, item_id: int) -> dict:
        """Return one item the user owns, or raise ClosetItemNotFound."""
        item = self._owned(user_id, item_id)
        if item is None:
            raise ClosetItemNotFound(f"closet item {item_id} not found for user {user_id}")
        return item

    def list_items(
        self,
        user_id: int,
        *,
        category: str | None = None,
        color: str | None = None,
        brand: str | None = None,
        fabric: str | None = None,
        status: str | None = _STATUS_ACTIVE,
    ) -> list[dict]:
        """List the user's items. Defaults to active items only; pass status=None
        for all statuses. Optional category/color/brand/fabric filters are ANDed
        (indexed access keeps large closets fast — specs/digital-closet.md)."""
        conditions = [kailash.FilterCondition("user_id", "eq", user_id)]
        if status is not None:
            conditions.append(kailash.FilterCondition("status", "eq", status))
        if category is not None:
            conditions.append(kailash.FilterCondition("category", "eq", _validate_category(category)))
        for field_name, value in (("color", color), ("brand", brand), ("fabric", fabric)):
            cleaned = _clean_str(value)
            if cleaned is not None:
                conditions.append(kailash.FilterCondition(field_name, "eq", cleaned))
        return self._express.list("ClosetItem", filters=conditions)

    # --- edit / lifecycle ---------------------------------------------------

    def update_item(self, user_id: int, item_id: int, **changes: object) -> dict:
        """Edit attributes of an owned item. Accepts category, the editable text
        attributes, tag_status, and tag_confidence. Unknown keys are rejected."""
        item = self.get_item(user_id, item_id)  # ownership check
        updates: dict = {}
        for key, value in changes.items():
            if key == "category":
                updates["category"] = _validate_category(value)
            elif key in _EDITABLE_TEXT:
                updates[key] = _clean_str(value)
            elif key == "tag_status":
                updates["tag_status"] = _validate_tag_status(value)
            elif key == "tag_confidence":
                updates["tag_confidence"] = _validate_confidence(value)
            else:
                raise InvalidClosetInput(f"field {key!r} is not editable")
        if updates:
            self._express.update("ClosetItem", item["id"], updates)
            logger.info(
                "closet.item.updated",
                extra={"user_id": user_id, "item_id": item["id"], "fields": list(updates)},
            )
        return self.get_item(user_id, item_id)

    def archive_item(self, user_id: int, item_id: int) -> dict:
        """Soft-remove: status -> archived (kept out of the default active list)."""
        item = self.get_item(user_id, item_id)  # ownership check
        self._express.update("ClosetItem", item["id"], {"status": _STATUS_ARCHIVED})
        logger.info("closet.item.archived", extra={"user_id": user_id, "item_id": item["id"]})
        return self.get_item(user_id, item_id)

    def delete_item(self, user_id: int, item_id: int) -> bool:
        """Permanently remove an owned item. Returns True if one was removed."""
        item = self._owned(user_id, item_id)
        if item is None:
            return False
        self._express.delete("ClosetItem", item["id"])
        logger.info("closet.item.deleted", extra={"user_id": user_id, "item_id": item_id})
        return True

    # --- helpers ------------------------------------------------------------

    def _owned(self, user_id: int, item_id: int) -> dict | None:
        rows = self._express.list(
            "ClosetItem",
            filters=[
                kailash.FilterCondition("id", "eq", item_id),
                kailash.FilterCondition("user_id", "eq", user_id),
            ],
        )
        return rows[0] if rows else None
