"""Shared fixtures. `db` gives each test a throwaway PostgreSQL database."""

import json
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


# --- api Lambda fixtures ---------------------------------------------------

ORIGIN_SECRET = "test-origin-secret"
BUCKET = "closet-photos-test"


@pytest.fixture
def aws_env(monkeypatch):
    """Fake AWS credentials and an S3 bucket, all inside moto."""
    import boto3
    from moto import mock_aws

    from functions.api import storage

    for k, v in {
        "AWS_ACCESS_KEY_ID": "testing",
        "AWS_SECRET_ACCESS_KEY": "testing",
        "AWS_SESSION_TOKEN": "testing",
        "AWS_DEFAULT_REGION": "us-east-1",
        "AWS_REGION": "us-east-1",
        "PHOTO_BUCKET": BUCKET,
    }.items():
        monkeypatch.setenv(k, v)
    storage.reset()
    with mock_aws():
        boto3.client("s3", region_name="us-east-1").create_bucket(Bucket=BUCKET)
        yield
    storage.reset()


@pytest.fixture
def api_db(db_url, monkeypatch):
    """Point the api Lambda at a migrated throwaway database."""
    from db.migrate import migrate
    from functions.api import db as apidb

    monkeypatch.setenv("LOCAL_DATABASE_URL", db_url)
    apidb.reset()
    conn = _connect(db_url)
    migrate(conn)
    try:
        yield conn
    finally:
        apidb.reset()
        conn.close()


class ApiClient:
    """Builds API Gateway HTTP API v2 events and calls the api handler."""

    def __init__(self):
        self.n = 0

    def event(
        self,
        route_key,
        sub="user-a",
        body=None,
        path_params=None,
        query=None,
        headers=None,
        email=None,
    ):
        self.n += 1
        method, path = route_key.split(" ", 1)
        for k, v in (path_params or {}).items():
            path = path.replace("{" + k + "}", str(v))
        hdrs = {"x-origin-verify": ORIGIN_SECRET} if headers is None else headers
        claims = {"sub": sub} if sub else {}
        if email:
            claims["email"] = email
        if body is not None and not isinstance(body, str):
            body = json.dumps(body)
        return {
            "version": "2.0",
            "routeKey": route_key,
            "rawPath": path,
            "headers": hdrs,
            "queryStringParameters": query,
            "pathParameters": path_params,
            "body": body,
            "isBase64Encoded": False,
            "requestContext": {
                "requestId": f"req-{self.n}",
                "http": {"method": method, "path": path, "sourceIp": "203.0.113.9"},
                "authorizer": {"jwt": {"claims": claims}} if claims else {},
            },
        }

    def call(self, route_key, **kw):
        from functions.api.handler import handler

        resp = handler(self.event(route_key, **kw), None)
        body = json.loads(resp["body"]) if resp.get("body") else None
        return resp["statusCode"], body, resp


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setenv("ORIGIN_VERIFY_SECRET", ORIGIN_SECRET)
    monkeypatch.delenv("ALLOW_MISSING_ORIGIN_SECRET", raising=False)
    return ApiClient()


@pytest.fixture
def app(api, api_db, aws_env):
    """Full stack: handler + migrated DB + moto S3."""
    return api
