## What and why

Closes #

## How it was tested

- [ ] `cd backend && make test && make lint` (if backend changed)
- [ ] `cd frontend && npm run lint && npm run build` (if frontend changed)
- [ ] Manual check:

## Checklist

- [ ] No secrets, keys, passwords, account IDs or `.pem` files (this repo is public)
- [ ] Every user-data query filters by the JWT `sub`
- [ ] No Amplify or other PaaS
- [ ] Docs and `docs/api.md` updated if the contract changed
