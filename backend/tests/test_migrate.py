"""Migrations runner (#109)."""

from pathlib import Path

import pg8000.native
import pytest

from db import migrate as m


def _tables(db) -> set[str]:
    rows = db.run("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
    return {r[0] for r in rows}


def test_applies_real_migrations_once(db):
    first = m.migrate(db)
    assert first[0] == "001_core.sql"
    assert {"users", "items", "outfit_requests", "outfits", "events"} <= _tables(db)
    assert m.migrate(db) == []
    rows = db.run("SELECT filename FROM schema_migrations ORDER BY filename")
    assert [r[0] for r in rows] == first


def test_applies_in_numeric_order(db, tmp_path: Path):
    (tmp_path / "002_b.sql").write_text("INSERT INTO log VALUES ('b');")
    (tmp_path / "001_a.sql").write_text("CREATE TABLE log(v text); INSERT INTO log VALUES ('a');")
    (tmp_path / "notes.txt").write_text("ignored")
    (tmp_path / "readme.sql").write_text("not numbered, ignored")
    assert m.migrate(db, tmp_path) == ["001_a.sql", "002_b.sql"]
    assert [r[0] for r in db.run("SELECT v FROM log")] == ["a", "b"]


def test_failing_file_rolls_back_and_stops(db, tmp_path: Path):
    (tmp_path / "001_ok.sql").write_text("CREATE TABLE ok_t(a int);")
    (tmp_path / "002_bad.sql").write_text("CREATE TABLE half_t(a int); SELECT no_such_fn();")
    (tmp_path / "003_never.sql").write_text("CREATE TABLE never_t(a int);")
    with pytest.raises(m.MigrationError) as exc:
        m.migrate(db, tmp_path)
    assert "002_bad.sql" in str(exc.value)
    tables = _tables(db)
    assert "ok_t" in tables
    assert "half_t" not in tables
    assert "never_t" not in tables
    applied = [r[0] for r in db.run("SELECT filename FROM schema_migrations")]
    assert applied == ["001_ok.sql"]
    # The connection is still usable, and fixing the file resumes from there.
    (tmp_path / "002_bad.sql").write_text("CREATE TABLE half_t(a int);")
    assert m.migrate(db, tmp_path) == ["002_bad.sql", "003_never.sql"]


def test_cli_uses_local_database_url(db_url, monkeypatch, capsys):
    monkeypatch.setenv("LOCAL_DATABASE_URL", db_url)
    assert m.main([]) == 0
    assert "001_core.sql" in capsys.readouterr().out
    assert m.main([]) == 0
    assert "nothing to apply" in capsys.readouterr().out


def test_cli_requires_local_database_url(monkeypatch):
    monkeypatch.delenv("LOCAL_DATABASE_URL", raising=False)
    assert m.main([]) == 2


def test_connect_url_parses(db_url):
    conn = m.connect_url(db_url)
    try:
        assert isinstance(conn, pg8000.native.Connection)
    finally:
        conn.close()
