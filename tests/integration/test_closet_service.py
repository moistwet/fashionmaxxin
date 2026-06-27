"""Tier-2 integration: ClosetService against a real DataFlow
(specs/digital-closet.md, W1-08 intake + CRUD).

NO mocking (rules/testing.md Tier 2). Real persistence; writes verified by read-back.
"""

from __future__ import annotations

import pytest

from fashionmaxxin.closet import ClosetItemNotFound, ClosetService, InvalidClosetInput
from fashionmaxxin.data import build_dataflow


@pytest.fixture
def svc():
    df = build_dataflow("sqlite::memory:")
    yield ClosetService(df)
    df.close()


# --- intake + read-back -----------------------------------------------------

@pytest.mark.integration
def test_add_item_persists_and_reads_back(svc):
    item = svc.add_item(1, category="top", color="Navy", brand="Uniqlo", fabric="cotton")
    read = svc.get_item(1, item["id"])
    assert read["category"] == "top"
    assert read["color"] == "Navy"
    assert read["brand"] == "Uniqlo"
    assert read["status"] == "active"
    assert read["tag_status"] == "confirmed"  # manual add


@pytest.mark.integration
def test_add_item_normalizes_category_and_blank_attrs(svc):
    item = svc.add_item(1, category="  TOP ", color="   ", size_label="Uniqlo M")
    read = svc.get_item(1, item["id"])
    assert read["category"] == "top"
    assert read["color"] is None  # blanked
    assert read["size_label"] == "Uniqlo M"


@pytest.mark.integration
@pytest.mark.parametrize("bad", ["hat", "", "   ", None])
def test_add_item_rejects_bad_category(svc, bad):
    with pytest.raises(InvalidClosetInput):
        svc.add_item(1, category=bad)


@pytest.mark.integration
def test_add_item_rejects_out_of_range_confidence(svc):
    with pytest.raises(InvalidClosetInput):
        svc.add_item(1, category="top", tag_confidence=1.5)


@pytest.mark.integration
@pytest.mark.regression
def test_tag_status_validated_against_allowlist(svc):
    # Reviewer MED: tag_status must be allowlisted like category, not free text.
    with pytest.raises(InvalidClosetInput):
        svc.add_item(1, category="top", tag_status="garbage")
    item = svc.add_item(1, category="top", tag_status="pending")  # valid
    with pytest.raises(InvalidClosetInput):
        svc.update_item(1, item["id"], tag_status="nope")


# --- browse / filter --------------------------------------------------------

@pytest.mark.integration
def test_list_filters_by_category_and_attrs(svc):
    svc.add_item(1, category="top", color="navy", brand="Uniqlo")
    svc.add_item(1, category="bottom", color="black", brand="Levi")
    svc.add_item(1, category="top", color="white", brand="Uniqlo")
    tops = svc.list_items(1, category="top")
    assert len(tops) == 2
    uniqlo = svc.list_items(1, brand="Uniqlo")
    assert len(uniqlo) == 2
    navy_tops = svc.list_items(1, category="top", color="navy")
    assert len(navy_tops) == 1


@pytest.mark.integration
def test_list_defaults_to_active_only(svc):
    a = svc.add_item(1, category="top")
    svc.add_item(1, category="bottom")
    svc.archive_item(1, a["id"])
    active = svc.list_items(1)
    assert all(i["status"] == "active" for i in active)
    assert len(active) == 1
    # status=None returns all
    assert len(svc.list_items(1, status=None)) == 2


# --- edit / lifecycle -------------------------------------------------------

@pytest.mark.integration
def test_update_item_edits_attributes(svc):
    item = svc.add_item(1, category="top", color="navy")
    updated = svc.update_item(1, item["id"], color="teal", brand="Patagonia", category="outerwear")
    assert updated["color"] == "teal"
    assert updated["brand"] == "Patagonia"
    assert updated["category"] == "outerwear"


@pytest.mark.integration
def test_update_item_rejects_unknown_field(svc):
    item = svc.add_item(1, category="top")
    with pytest.raises(InvalidClosetInput, match="not editable"):
        svc.update_item(1, item["id"], status="archived")  # status is owned by archive_item


@pytest.mark.integration
def test_archive_then_delete(svc):
    item = svc.add_item(1, category="dress")
    svc.archive_item(1, item["id"])
    assert svc.get_item(1, item["id"])["status"] == "archived"
    assert svc.delete_item(1, item["id"]) is True
    with pytest.raises(ClosetItemNotFound):
        svc.get_item(1, item["id"])
    assert svc.delete_item(1, item["id"]) is False  # already gone


# --- cross-user isolation ---------------------------------------------------

@pytest.mark.integration
def test_user_cannot_access_another_users_item(svc):
    item = svc.add_item(1, category="top")
    # User 2 cannot see, get, update, archive, or delete user 1's item.
    assert svc.list_items(2) == []
    with pytest.raises(ClosetItemNotFound):
        svc.get_item(2, item["id"])
    with pytest.raises(ClosetItemNotFound):
        svc.update_item(2, item["id"], color="x")
    with pytest.raises(ClosetItemNotFound):
        svc.archive_item(2, item["id"])
    assert svc.delete_item(2, item["id"]) is False
    # User 1's item is untouched.
    assert svc.get_item(1, item["id"])["status"] == "active"
