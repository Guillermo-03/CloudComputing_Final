"""Database connection for the api Lambda.

Local:  LOCAL_DATABASE_URL (Docker Postgres, no TLS).
AWS:    credentials from the Secrets Manager secret DB_SECRET_NAME (RDS-managed:
        JSON with username and password), host DB_HOST, database DB_NAME, port 5432,
        TLS verified against the RDS CA bundle shipped in the zip.

The secret and the connection are cached at module level so warm invocations reuse
them; a dead connection is replaced once. All user-data queries live in repo.py.
"""

from __future__ import annotations

import json
import os
import ssl
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pg8000.native
from pg8000.exceptions import DatabaseError, InterfaceError

from db.migrate import connect_url

__all__ = ["InterfaceError", "get_connection", "reset", "ssl_context", "transaction"]

CA_BUNDLE = Path(__file__).resolve().parent / "rds-global-bundle.pem"

_conn: pg8000.native.Connection | None = None
_conn_key: tuple | None = None
_secret: dict | None = None
_secrets = None


def reset() -> None:
    """Drop cached state (tests, or after config changes)."""
    global _conn, _conn_key, _secret, _secrets
    if _conn is not None:
        try:
            _conn.close()
        except Exception:  # noqa: BLE001, S110 - already dead
            pass
    _conn = _conn_key = _secret = _secrets = None


def _secrets_client():
    global _secrets
    if _secrets is None:
        import boto3

        _secrets = boto3.client("secretsmanager")
    return _secrets


def _load_secret(name: str) -> dict:
    global _secret
    if _secret is None:
        raw = _secrets_client().get_secret_value(SecretId=name)["SecretString"]
        _secret = json.loads(raw)
    return _secret


def ssl_context() -> ssl.SSLContext:
    """Verified TLS: RDS CA bundle if bundled, otherwise the system trust store."""
    if CA_BUNDLE.exists():
        return ssl.create_default_context(cafile=str(CA_BUNDLE))
    return ssl.create_default_context()


def _config_key() -> tuple:
    local = os.environ.get("LOCAL_DATABASE_URL")
    if local:
        return ("local", local)
    return (
        "aws",
        os.environ.get("DB_SECRET_NAME", ""),
        os.environ.get("DB_HOST", ""),
        os.environ.get("DB_NAME", ""),
    )


def _connect(key: tuple) -> pg8000.native.Connection:
    if key[0] == "local":
        return connect_url(key[1])
    _, secret_name, host, database = key
    if not (secret_name and host):
        raise RuntimeError("database not configured: set DB_SECRET_NAME and DB_HOST")
    secret = _load_secret(secret_name)
    return pg8000.native.Connection(
        user=secret["username"],
        password=secret["password"],
        host=host,
        port=5432,
        database=database or "postgres",
        ssl_context=ssl_context(),
        timeout=10,
    )


def _alive(conn: pg8000.native.Connection) -> bool:
    try:
        conn.run("SELECT 1")
        return True
    except Exception:  # noqa: BLE001 - closed socket, aborted transaction, etc.
        return False


def get_connection() -> pg8000.native.Connection:
    """Return the cached connection, reconnecting once if it is dead."""
    global _conn, _conn_key, _secret
    key = _config_key()
    if _conn is not None and _conn_key == key and _alive(_conn):
        return _conn
    if _conn is not None:
        reset_conn = _conn
        _conn = None
        try:
            reset_conn.close()
        except Exception:  # noqa: BLE001, S110 - already dead
            pass
    try:
        _conn = _connect(key)
    except DatabaseError:
        # The cached secret may be stale after an RDS-managed rotation: reload once.
        if key[0] != "aws" or _secret is None:
            raise
        _secret = None
        _conn = _connect(key)
    _conn_key = key
    return _conn


@contextmanager
def transaction(conn: pg8000.native.Connection) -> Iterator[pg8000.native.Connection]:
    """BEGIN ... COMMIT, or ROLLBACK and re-raise on any exception."""
    conn.run("BEGIN")
    try:
        yield conn
    except BaseException:
        try:
            conn.run("ROLLBACK")
        except Exception:  # noqa: BLE001, S110 - the connection itself failed
            pass
        raise
    else:
        conn.run("COMMIT")
