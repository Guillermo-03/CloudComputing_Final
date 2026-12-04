# Backend

Python 3.13 Lambdas and the shared `ai_core` library.

```
backend/
├── ai_core/          pure library: LLM client, fetcher/parser, weather, outfit logic, prompts/
├── functions/
│   ├── api/          in the VPC: REST routes for items, uploads, outfits, events; internal actions
│   └── ai/           outside the VPC: imports, photo tags, weather, POST /outfits
├── db/               numbered SQL migrations + migrate.py
├── evals/            evaluation sets (roadmap)
└── tests/            pytest; DB tests use a throwaway database
```

## Commands (run from `backend/`)

| Task | Command |
|---|---|
| Set up | `make venv` (Python 3.13 virtualenv with dev deps) |
| Start the local DB | `make db-up` (Docker: PostgreSQL 16 + pgvector on port 5433) |
| Test | `make test` (DB tests skip if the DB isn't running) |
| Lint | `make lint` (ruff check + format check) |
| Format | `make fmt` |
| Build zips | `./build.sh` → `dist/api.zip`, `dist/ai.zip` |

Lambda handler names: `functions.api.handler.handler` and `functions.ai.handler.handler`.

## Migrations

Numbered files in `db/` (`001_core.sql`, `002_...sql`) are applied in order, one
transaction each, and recorded in `schema_migrations`. A failing file is rolled back and
the run stops. Never edit an applied file; add a new one.

| Where | How |
|---|---|
| Local | `LOCAL_DATABASE_URL=postgresql://closet:closet-local-only@localhost:5433/closet .venv/bin/python -m db.migrate` |
| AWS (RDS is private) | Invoke the api Lambda with `{"internal": true, "action": "migrate", "payload": {}}` |

## api Lambda

`handler.py` sends internal events (`internal: true` and no `requestContext`) to
`internal.py`, and API Gateway events through origin check, `router.py`, auth and
`routes.py`. All user-data SQL lives in `repo.py` (`UserRepo`), and every query filters by
the caller's `sub`. `tests/test_api_db.py` scans that file to enforce it.

Environment variables:

| Name | Purpose |
|---|---|
| `DB_SECRET_NAME` | Secrets Manager secret with `username` and `password` (the RDS-managed master secret) |
| `DB_HOST`, `DB_NAME` | RDS endpoint and database (port 5432, TLS verified against the bundled RDS CA) |
| `PHOTO_BUCKET` | S3 bucket for photos (`uploads/<sub>/<uuid>.<ext>`) |
| `ORIGIN_VERIFY_SECRET` | Value Cloudflare sends in `X-Origin-Verify` |
| `AWS_REGION` | Set by Lambda; used for regional S3 URLs (default `us-east-1`) |
| `LOCAL_DATABASE_URL` | Local only: use the Docker DB instead of Secrets Manager (no TLS) |

`./build.sh api` downloads the public RDS CA bundle
(`truststore.pki.rds.amazonaws.com/global/global-bundle.pem`) into the zip as
`functions/api/rds-global-bundle.pem`. It is never committed.

The ai Lambda calls internal actions through `functions/ai/internal.py` (needs
`API_FUNCTION_NAME`); see the internal invoke contract in `docs/api.md`.

Copy `.env.example` to `.env` for local values. `.env` is git-ignored; real values live
in Lambda configuration or Secrets Manager. Never commit them.
