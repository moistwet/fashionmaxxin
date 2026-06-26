"""Tier-2 integration: the DataFlow layer against a real on-disk SQLite file.

NO mocking (rules/testing.md Tier 2). Proves (a) a missing file is created
(`?mode=rwc` normalization), and (b) writes persist across a fresh connection —
the read-back is on a SECOND DataFlow opened on the same file, not the writer.
"""

from __future__ import annotations

import pytest

from fashionmaxxin.data import build_dataflow


@pytest.mark.integration
def test_file_db_created_and_persists_across_reconnect(tmp_path):
    db_path = tmp_path / "fmx_it.db"
    url = f"sqlite:///{db_path}"
    assert not db_path.exists()

    # Writer connection: file must be created despite not existing.
    writer = build_dataflow(url)
    assert db_path.exists()  # ?mode=rwc created it
    user = writer.express.create(
        "User", {"email": "persist@fmx.io", "password_hash": "h"}
    )
    item = writer.express.create(
        "ClosetItem", {"user_id": user["id"], "category": "jacket", "brand": "Acme"}
    )
    writer.close()

    # Fresh reader connection on the SAME file — proves the bytes hit disk.
    reader = build_dataflow(url, auto_migrate=False)
    got_user = reader.express.read("User", user["id"])
    got_item = reader.express.read("ClosetItem", item["id"])
    reader.close()

    assert got_user["email"] == "persist@fmx.io"
    assert got_item["category"] == "jacket"
    assert got_item["brand"] == "Acme"


@pytest.mark.integration
def test_list_returns_persisted_rows(tmp_path):
    url = f"sqlite:///{tmp_path / 'fmx_list.db'}"
    df = build_dataflow(url)
    for cat in ("shirt", "jeans", "coat"):
        df.express.create("ClosetItem", {"user_id": 1, "category": cat})
    rows = df.express.list("ClosetItem")
    df.close()
    assert {r["category"] for r in rows} == {"shirt", "jeans", "coat"}
