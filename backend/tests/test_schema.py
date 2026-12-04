"""Schema v1 constraints (#108)."""

import uuid

import pytest
from pg8000.exceptions import DatabaseError

from db.migrate import migrate

USER_TABLES = ["items", "outfit_requests", "outfits", "events"]


@pytest.fixture
def mdb(db):
    migrate(db)
    db.run("INSERT INTO users (sub, email) VALUES ('u1', 'a@example.com')")
    return db


def _item(db, **over):
    vals = {
        "name": "Shirt",
        "category": "top",
        "colors": ["#aabbcc"],
        "warmth": 3,
        "formality": 2,
        "availability": "available",
        "tag_source": "manual",
    }
    vals.update(over)
    rows = db.run(
        "INSERT INTO items (user_sub, name, category, colors, warmth, formality, "
        "availability, tag_source) VALUES ('u1', :name, :category, CAST(:colors AS text[]), "
        ":warmth, :formality, :availability, :tag_source) RETURNING id",
        **vals,
    )
    return rows[0][0]


def test_valid_item_inserts_with_defaults(mdb):
    item_id = mdb.run(
        "INSERT INTO items (user_sub, name, category, colors, warmth, formality) "
        "VALUES ('u1', 'Tee', 'top', '{#000000}', 1, 1) RETURNING id"
    )[0][0]
    row = mdb.run("SELECT availability, tag_source FROM items WHERE id = :i", i=item_id)
    assert row == [["available", "manual"]]
    assert _item(mdb)


@pytest.mark.parametrize(
    "over",
    [
        {"category": "hat"},
        {"warmth": 0},
        {"warmth": 6},
        {"formality": 9},
        {"colors": []},
        {"colors": ["#AABBCC"]},
        {"colors": ["red"]},
        {"colors": ["#aabbcc"] * 6},
        {"name": ""},
        {"name": "x" * 81},
        {"availability": "lost"},
        {"tag_source": "magic"},
    ],
)
def test_item_checks_reject_bad_values(mdb, over):
    with pytest.raises(DatabaseError):
        _item(mdb, **over)


def test_every_user_table_has_user_sub_and_index(mdb):
    for table in USER_TABLES:
        cols = mdb.run(
            "SELECT column_name, is_nullable FROM information_schema.columns "
            "WHERE table_name = :t AND column_name = 'user_sub'",
            t=table,
        )
        assert cols == [["user_sub", "NO"]], table
        idx = mdb.run("SELECT indexdef FROM pg_indexes WHERE tablename = :t", t=table)
        assert any("(user_sub" in r[0] for r in idx), table


def _outfit(db):
    req = db.run("INSERT INTO outfit_requests (user_sub) VALUES ('u1') RETURNING id")[0][0]
    return db.run(
        "INSERT INTO outfits (request_id, user_sub, position, item_ids, reason) "
        "VALUES (:r, 'u1', 1, ARRAY[CAST(:i AS uuid)], 'ok') RETURNING id",
        r=req,
        i=str(uuid.uuid4()),
    )[0][0]


def test_outfit_needs_at_least_one_item(mdb):
    req = mdb.run("INSERT INTO outfit_requests (user_sub) VALUES ('u1') RETURNING id")[0][0]
    with pytest.raises(DatabaseError):
        mdb.run(
            "INSERT INTO outfits (request_id, user_sub, position, item_ids) "
            "VALUES (:r, 'u1', 1, '{}')",
            r=req,
        )


def test_duplicate_client_event_id_rejected(mdb):
    outfit = _outfit(mdb)
    ce = uuid.uuid4()
    sql = (
        "INSERT INTO events (user_sub, client_event_id, type, outfit_id) "
        "VALUES ('u1', :ce, 'save', :o)"
    )
    mdb.run(sql, ce=ce, o=outfit)
    with pytest.raises(DatabaseError):
        mdb.run(sql, ce=ce, o=outfit)


def test_event_type_checked(mdb):
    outfit = _outfit(mdb)
    with pytest.raises(DatabaseError):
        mdb.run(
            "INSERT INTO events (user_sub, client_event_id, type, outfit_id) "
            "VALUES ('u1', :ce, 'like', :o)",
            ce=uuid.uuid4(),
            o=outfit,
        )


def test_deleting_user_cascades(mdb):
    _item(mdb)
    outfit = _outfit(mdb)
    mdb.run(
        "INSERT INTO events (user_sub, client_event_id, type, outfit_id) "
        "VALUES ('u1', :ce, 'wore', :o)",
        ce=uuid.uuid4(),
        o=outfit,
    )
    mdb.run("DELETE FROM users WHERE sub = 'u1'")
    for table in USER_TABLES:
        assert mdb.run(f"SELECT count(*) FROM {table}") == [[0]]  # noqa: S608
