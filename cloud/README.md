# Cloud guides

One AWS or Cloudflare Console guide per tier. Every resource is created **by hand** in
the Console: no Amplify, no PaaS, no infrastructure-as-code generators.

Each guide lists:
- the steps to click, with exact values
- why each setting matters
- the non-secret values to record
- a command that checks it worked

Use placeholders like `DOMAIN`, `<account-id>` and `<bucket>`. **Never** commit account
IDs, keys, passwords or screenshots that show them; this repo is public.

`policies/` holds IAM, bucket and CORS JSON with placeholders.

## Guides, in order

Start with `CHECKLIST.md`: the ordered plan, the values to record and where each one goes.

| Guide | Issue | What |
|---|---|---|
| `00-learner-lab-spike.md` | #99 | What the lab allows |
| `00-conventions.md` | #105 | Tags, cost estimate, budget, stop/start plan |
| `01-cloudflare-dns.md` | #100 | Domain DNS on Cloudflare |
| `02-network.md` | #106 | VPC, private subnets, security groups, endpoints |
| `03-rds.md` | #107 | Private PostgreSQL 16 with pgvector |
| `04-s3-website-and-cloudflare.md` | #101, #102 | SPA bucket, `app.DOMAIN`, TLS and cache rules, deploy |
| `05-turnstile.md` | #104 | Turnstile widget and keys |
| `06-cognito.md` | #110 | User pool, managed login, PKCE app client |
| `07-google-sign-in.md` | #111 | Google as an identity provider |
| `08-photo-bucket.md` | #120 | Private photo bucket, CORS, lifecycle |
| `09-lambdas.md` | #116 | `api` and `ai` Lambdas, migration |
| `10-api-gateway.md` | #117 | HTTP API, JWT authorizer, CORS, throttling, logs |
| `11-api-custom-domain.md` | #118 | `api.DOMAIN`, ACM, origin secret |
| `12-cloudflare-security.md` | #103 | DDoS, WAF, rate limiting, bots |
| `13-teardown.md` | #144 | Between sessions and full teardown (draft) |
