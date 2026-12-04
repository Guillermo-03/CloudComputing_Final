"""Shared fixtures. `db` gives each test a throwaway PostgreSQL database."""

import os
import uuid
from urllib.parse import urlparse

import pg8000.native
import pytest

ADMIN_URL = os.environ.get(
    "LOCAL_DATABASE_URL", "postgresql://closet:closet-local-only@localhost:5433/closet"
)


def _connect(url: str, database: str | None = None) -> pg8000.native.Connection:
    u = urlparse(url)
    return pg8000.native.Connection(
        user=u.username,
        password=u.password,
        host=u.hostname,
        port=u.port or 5432,
        database=database or u.path.lstrip("/"),
    )


@pytest.fixture
def db_url():
    """Create an empty database, yield its URL, drop it afterwards."""
    name = f"test_{uuid.uuid4().hex[:12]}"
    try:
        admin = _connect(ADMIN_URL)
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"local database not running (make db-up): {exc}")
    admin.run(f"CREATE DATABASE {name}")
    u = urlparse(ADMIN_URL)
    url = f"{u.scheme}://{u.username}:{u.password}@{u.hostname}:{u.port}/{name}"
    try:
        yield url
    finally:
        admin.run(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)")
        admin.close()


@pytest.fixture
def db(db_url):
    conn = _connect(db_url)
    try:
        yield conn
    finally:
        conn.close()
