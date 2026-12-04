# Contributing

## Branches

- `main`: production. Changes arrive only through a `staging → main` PR, merged by a human with a **merge commit**.
- `staging`: integration. Topic PRs are **squash-merged** here.
- Topic branches: `feat/…`, `fix/…`, `chore/…`, `docs/…`, cut from `staging`.

Never push directly to `main` or `staging`.

## Commits

Conventional style: `feat(api): add items CRUD`, `fix(frontend): …`, `docs(cloud): …`.

## Before opening a PR

1. Run the tests and lint for every area you touched (see the Commands table in `CLAUDE.md`).
2. Check the diff for secrets, account IDs and `.pem` files.
3. Fill in the PR template.
