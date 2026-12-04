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

Copy `.env.example` to `.env` for local values. `.env` is git-ignored; real values live
in Lambda configuration or Secrets Manager. Never commit them.
