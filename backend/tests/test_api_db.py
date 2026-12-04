"""User-scoped DB access layer (#114)."""

import ast
import inspect
import json
import re
import ssl

import pytest

from functions.api import db as apidb
from functions.api import repo as repo_mod
from functions.api.repo import UserRepo

USER_TABLES = ("items", "outfits", "outfit_requests", "events")
_TOUCHES = re.compile(r"\b(FROM|INTO|UPDATE|JOIN)\s+(" + "|".join(USER_TABLES) + r")\b", re.I)


def test_connection_is_reused_across_warm_invocations(api_db):
    first = apidb.get_connection()
    second = apidb.get_connection()
    assert first is second
    assert second.run("SELECT 1") == [[1]]


def test_dead_connection_reconnects_once(api_db):
    first = apidb.get_connection()
    first.close()
    second = apidb.get_connection()
    assert second is not first
    assert second.run("SELECT 1") == [[1]]


def test_transaction_commits_and_rolls_back(api_db):
    conn = apidb.get_connection()
    with apidb.transaction(conn):
        conn.run("INSERT INTO users (sub) VALUES ('t1')")
    with pytest.raises(RuntimeError):
        with apidb.transaction(conn):
            conn.run("INSERT INTO users (sub) VALUES ('t2')")
            raise RuntimeError("abort")
    rows = conn.run("SELECT sub FROM users ORDER BY sub")
    assert rows == [["t1"]]


@pytest.mark.parametrize("bad", ["", None, "   ", 123])
def test_user_repo_refuses_empty_sub(bad):
    with pytest.raises(ValueError):
        UserRepo(object(), bad)


def test_every_user_table_query_filters_by_user_sub():
    """Footgun 2: each SQL string touching a user table must reference user_sub."""
    tree = ast.parse(inspect.getsource(repo_mod))
    sql = [
        n.value
        for n in ast.walk(tree)
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and _TOUCHES.search(n.value)
    ]
    assert len(sql) >= 10  # sanity: the scan finds the repo's queries
    for s in sql:
        is_plain_insert = s.lstrip().upper().startswith("INSERT") and " SELECT " not in s.upper()
        if is_plain_insert:
            assert "user_sub" in s and ":sub" in s, f"insert without user_sub: {s}"
        else:
            assert re.search(r"user_sub\s*=\s*:sub", s), f"query without user_sub filter: {s}"
    # Queries are fixed strings; no f-strings or %-formatting that could drop the filter.
    assert not any(isinstance(n, ast.JoinedStr) for n in ast.walk(tree))


def test_repo_scopes_reads_to_its_user(api_db):
    conn = apidb.get_connection()
    a = UserRepo(conn, "user-a")
    b = UserRepo(conn, "user-b")
    a.ensure_user("a@example.com")
    b.ensure_user(None)
    item = a.create_item(
        {"name": "Tee", "category": "top", "colors": ["#000000"], "warmth": 2, "formality": 1}
    )
    assert a.get_item(item["id"])["name"] == "Tee"
    assert b.get_item(item["id"]) is None
    assert b.list_items() == []
    assert b.delete_item(item["id"]) is None
    assert a.get_item(item["id"]) is not None


def test_ensure_user_keeps_email_when_claim_missing(api_db):
    conn = apidb.get_connection()
    UserRepo(conn, "u").ensure_user("a@example.com")
    UserRepo(conn, "u").ensure_user(None)
    assert conn.run("SELECT email FROM users WHERE sub = 'u'") == [["a@example.com"]]


# --- AWS mode (Secrets Manager + TLS) ------------------------------------------


class FakeSecrets:
    def __init__(self):
        self.calls = 0

    def get_secret_value(self, SecretId):  # noqa: N803
        self.calls += 1
        assert SecretId == "rds!cluster-test"
        return {"SecretString": json.dumps({"username": "closet", "password": "pw"})}


class FakeConn:
    instances: list = []

    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.closed = False
        FakeConn.instances.append(self)

    def run(self, sql, **params):
        if self.closed:
            raise apidb.InterfaceError("network error")
        return [[1]]

    def close(self):
        self.closed = True


@pytest.fixture
def aws_mode(monkeypatch, tmp_path):
    monkeypatch.delenv("LOCAL_DATABASE_URL", raising=False)
    monkeypatch.setenv("DB_SECRET_NAME", "rds!cluster-test")
    monkeypatch.setenv("DB_HOST", "db.example.internal")
    monkeypatch.setenv("DB_NAME", "closet")
    fake = FakeSecrets()
    FakeConn.instances = []
    apidb.reset()
    monkeypatch.setattr(apidb, "_secrets_client", lambda: fake)
    monkeypatch.setattr(apidb.pg8000.native, "Connection", FakeConn)
    yield fake
    apidb.reset()


def test_aws_mode_reads_secret_once_and_uses_tls(aws_mode):
    c1 = apidb.get_connection()
    c2 = apidb.get_connection()
    assert c1 is c2
    kw = c1.kwargs
    assert kw["user"] == "closet" and kw["password"] == "pw"
    assert kw["host"] == "db.example.internal" and kw["database"] == "closet"
    assert kw["port"] == 5432
    ctx = kw["ssl_context"]
    assert isinstance(ctx, ssl.SSLContext)
    assert ctx.verify_mode == ssl.CERT_REQUIRED and ctx.check_hostname
    # Reconnect after a dead connection reuses the cached secret.
    c1.close()
    c3 = apidb.get_connection()
    assert c3 is not c1
    assert aws_mode.calls == 1


def test_stale_secret_after_rotation_is_reloaded_once(aws_mode, monkeypatch):
    apidb.get_connection().close()  # warm container: secret cached, connection dead
    attempts = []

    class RotatedConn(FakeConn):
        def __init__(self, **kwargs):
            attempts.append(kwargs["password"])
            if len(attempts) == 1:
                raise apidb.DatabaseError("password authentication failed")
            super().__init__(**kwargs)

    monkeypatch.setattr(apidb.pg8000.native, "Connection", RotatedConn)
    conn = apidb.get_connection()
    assert isinstance(conn, RotatedConn)
    assert len(attempts) == 2
    assert aws_mode.calls == 2  # secret fetched again after the auth failure


def test_ssl_context_uses_bundled_rds_ca(monkeypatch, tmp_path):
    calls = {}
    real = ssl.create_default_context

    def spy(*a, **kw):
        calls.update(kw)
        return real()

    bundle = tmp_path / "rds-global-bundle.pem"
    bundle.write_text("placeholder")
    monkeypatch.setattr(apidb, "CA_BUNDLE", bundle)
    monkeypatch.setattr(apidb.ssl, "create_default_context", spy)
    apidb.ssl_context()
    assert calls.get("cafile") == str(bundle)


def test_missing_db_config_raises(monkeypatch):
    monkeypatch.delenv("LOCAL_DATABASE_URL", raising=False)
    monkeypatch.delenv("DB_SECRET_NAME", raising=False)
    apidb.reset()
    with pytest.raises(RuntimeError):
        apidb.get_connection()
