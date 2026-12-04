"""Apply numbered SQL migrations (NNN_name.sql) in order, one transaction per file.

Local:   LOCAL_DATABASE_URL=postgresql://... python -m db.migrate
AWS:     the api Lambda's internal `migrate` action calls migrate(conn).

Applied files are recorded in schema_migrations. A failing file is rolled back and
stops the run; files after it are not applied.
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path
from urllib.parse import unquote, urlparse

import pg8000.native

MIGRATIONS_DIR = Path(__file__).resolve().parent
_NUMBERED = re.compile(r"^(\d+)_[\w.-]+\.sql$")
# Arbitrary constant so concurrent runners take turns.
_LOCK_KEY = 686_001


class MigrationError(RuntimeError):
    pass


def pending_files(directory: Path) -> list[Path]:
    files = [p for p in directory.iterdir() if p.is_file() and _NUMBERED.match(p.name)]
    return sorted(files, key=lambda p: (int(_NUMBERED.match(p.name).group(1)), p.name))


def migrate(conn: pg8000.native.Connection, directory: Path | str | None = None) -> list[str]:
    """Apply every unapplied migration; return the filenames applied by this call."""
    directory = Path(directory) if directory else MIGRATIONS_DIR
    conn.run(
        "CREATE TABLE IF NOT EXISTS schema_migrations ("
        " filename text PRIMARY KEY,"
        " applied_at timestamptz NOT NULL DEFAULT now())"
    )
    applied: list[str] = []
    for path in pending_files(directory):
        sql = path.read_text(encoding="utf-8")
        conn.run("BEGIN")
        try:
            conn.run("SELECT pg_advisory_xact_lock(:k)", k=_LOCK_KEY)
            done = conn.run("SELECT 1 FROM schema_migrations WHERE filename = :f", f=path.name)
            if done:
                conn.run("COMMIT")
                continue
            # No parameters: pg8000 uses the simple query protocol, so a file may
            # hold many statements, including $$-quoted function bodies.
            conn.run(sql)
            conn.run("INSERT INTO schema_migrations (filename) VALUES (:f)", f=path.name)
            conn.run("COMMIT")
        except Exception as exc:
            conn.run("ROLLBACK")
            raise MigrationError(f"{path.name} failed and was rolled back: {exc}") from exc
        applied.append(path.name)
    return applied


def connect_url(url: str, ssl_context=None) -> pg8000.native.Connection:
    u = urlparse(url)
    return pg8000.native.Connection(
        user=unquote(u.username or ""),
        password=unquote(u.password) if u.password else None,
        host=u.hostname or "localhost",
        port=u.port or 5432,
        database=u.path.lstrip("/") or None,
        ssl_context=ssl_context,
    )


def main(argv: list[str] | None = None) -> int:
    url = os.environ.get("LOCAL_DATABASE_URL")
    if not url:
        print("LOCAL_DATABASE_URL is not set", file=sys.stderr)
        return 2
    conn = connect_url(url)
    try:
        applied = migrate(conn)
    except MigrationError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    finally:
        conn.close()
    if applied:
        for name in applied:
            print(f"applied {name}")
    else:
        print("nothing to apply")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
