# Cloud setup checklist (Fri Dec 4 to Sun Dec 6)

Tick as you go. Each line links to its guide. **Start RDS at the start of each session and
stop it at the end** (guide 00, section E).

## Friday: foundations
- [ ] **01** DNS on Cloudflare, zone **Active** (do first; it can take hours)
- [ ] **00 spike** Learner Lab checks done, `docs/learner-lab-findings.md` filled in
- [ ] **00 conventions** Budget tried, tag `project=ai-closet` agreed, cost log started
- [ ] **02** VPC, 2 private subnets, `sg-lambda` / `sg-rds` / `sg-endpoint`, Secrets Manager
      + S3 endpoints, no `0.0.0.0/0` route
- [ ] **03** RDS `ai-closet-db` creating (do 04 and 05 while it waits), then record the endpoint
      and secret name
- [ ] **04** `app.DOMAIN` bucket + policy, Cloudflare CNAME, Full (strict) + Flexible rule for
      `app`, HTTPS/TLS 1.2/HSTS, cache rules, placeholder page live
- [ ] **05** Turnstile widget
- [ ] **08** Photo bucket, CORS, lifecycle
- [ ] **06** Cognito pool, domain, SPA client, managed login style, test user gets a `?code=`
- [ ] Stop RDS

## Saturday: identity and API
- [ ] **07** Google sign-in on managed login, a `google_…` user exists
- [ ] Generate the origin secret (`openssl rand -hex 32`) into your password manager
- [ ] **09** `cd backend && ./build.sh`, both Lambdas, `migrate` then `ping` OK
- [ ] **10** HTTP API, 13 routes, JWT authorizer on all, CORS, throttling, access logs;
      401 without token
- [ ] **11** ACM cert, `api.DOMAIN` custom domain, proxied CNAME, Transform Rule, default
      endpoint disabled; 401 via Cloudflare, 403 when bypassing
- [ ] **12** DDoS confirmed, Free Managed Ruleset on, rate limit rule, Bot Fight Mode decision;
      429 test
- [ ] Production `.env.production.local`, build, deploy, purge (guide 04, section G)
- [ ] Stop RDS

## Sunday: evidence and demo
- [ ] End-to-end in the browser: sign up, Google sign-in, upload + tag, import, outfits
- [ ] Re-run each guide's **Verify** block; save outputs and screenshots (cropped) in `docs/`
- [ ] Walk through **13** (teardown order) so you can explain it; don't tear down before grading
- [ ] Final cost log line; stop RDS

## Values to paste back to Claude (all non-secret)
Never paste ARNs (they contain the account ID), keys, passwords, tokens or presigned URLs.

| Value | From guide | Example shape |
|---|---|---|
| Domain | 01 | `example.com` |
| Learner Lab findings table (pass/fail) and budget result | 00 | |
| Private subnet AZs | 02 | `us-east-1a`, `us-east-1b` |
| RDS PostgreSQL version | 03 | `16.x` |
| RDS endpoint hostname | 03 | `ai-closet-db.<random>.us-east-1.rds.amazonaws.com` |
| RDS secret **name** | 03 | `rds!db-<uuid>` |
| Photo bucket name | 08 | `ai-closet-photos-<random>` |
| Turnstile site key | 05 | `0x4AAAA…` (public) |
| User pool ID | 06 | `us-east-1_XXXXXXXXX` |
| App client ID | 06 | 26-character string |
| Cognito domain | 06 | `ai-closet-<random>.auth.us-east-1.amazoncognito.com` |
| Token lifetimes, password policy | 06 | |
| OpenAI model ID | 09 | |
| `migrate` result and `ping` `db_version` | 09 | |
| API ID | 10 | 10-character string |
| API Gateway domain target | 11 | `d-xxxxxxxxxx.execute-api.us-east-1.amazonaws.com` |
| Rate limit threshold, Bot Fight Mode decision | 12 | `60 / 10 s / IP, block 10 s`; `off` |
| Any step that failed, with the exact error text (IDs and ARNs removed) | any | |

## Where each value goes

### Frontend (`frontend/.env.local` for dev, `frontend/.env.production.local` for the deploy build; both git-ignored)
Every `VITE_` value ends up in the public JavaScript bundle. **Never put a secret here.**

| Variable | Dev (`.env.local`) | Production (`.env.production.local`) |
|---|---|---|
| `VITE_API_MODE` | `mock` or the live value | the live (non-mock) value from `frontend/README.md` |
| `VITE_AUTH_MODE` | `mock` or the live value | the live (non-mock) value from `frontend/README.md` |
| `VITE_API_BASE_URL` | empty (mock) or `https://api.DOMAIN` | `https://api.DOMAIN` |
| `VITE_COGNITO_DOMAIN` | `https://ai-closet-<random>.auth.us-east-1.amazoncognito.com` | same |
| `VITE_COGNITO_CLIENT_ID` | app client ID | same |
| `VITE_COGNITO_REDIRECT_URI` | `http://localhost:5173/` | `https://app.DOMAIN/` |
| `VITE_COGNITO_LOGOUT_URI` | `http://localhost:5173/` | `https://app.DOMAIN/` |
| `VITE_TURNSTILE_SITE_KEY` | test key `1x00000000000000000000AA` or the real site key | real site key |

(Check `frontend/README.md` for whether `VITE_COGNITO_DOMAIN` wants `https://` or the bare host.)

### Lambda environment variables (set in the Console, guide 09)
| Variable | `ai-closet-api` | `ai-closet-ai` | Value from | Secret? |
|---|:-:|:-:|---|:-:|
| `DB_SECRET_NAME` | yes | | RDS secret name (03) | no (a name) |
| `DB_HOST` | yes | | RDS endpoint (03) | no |
| `DB_NAME` | yes | | `closet` | no |
| `PHOTO_BUCKET` | yes | yes | photo bucket (08) | no |
| `API_FUNCTION_NAME` | | yes | `ai-closet-api` | no |
| `OPENAI_MODEL` | | yes | model ID (09) | no |
| `AI_DISABLED` | | yes | `false` (kill switch: `true`) | no |
| `ORIGIN_VERIFY_SECRET` | yes | yes | `openssl rand -hex 32`, same value in the Cloudflare Transform Rule (11) | **yes** |
| `OPENAI_API_KEY` | | yes | OpenAI dashboard | **yes** |
| `TURNSTILE_SECRET_KEY` | | yes | Turnstile widget (05) | **yes** |

### Other places values go
| Value | Goes into |
|---|---|
| User pool ID | JWT authorizer issuer `https://cognito-idp.us-east-1.amazonaws.com/<user-pool-id>` (10) |
| App client ID | JWT authorizer audience (10) |
| Cognito domain | Google OAuth client: JS origin and redirect `…/oauth2/idpresponse` (07) |
| Google client ID and **secret** | Cognito Google IdP only (07) |
| ACM validation CNAME | Cloudflare DNS, **DNS only** (11) |
| API Gateway domain target | Cloudflare `api` CNAME, proxied (11) |
| Cloudflare purge token and zone ID | your shell env for `frontend/deploy.sh` only (04) |

## Secrets: the only places they may live
| Secret | Allowed locations |
|---|---|
| RDS master password | Secrets Manager (RDS-managed). Nobody reads it |
| `ORIGIN_VERIFY_SECRET` | password manager, Cloudflare Transform Rule, both Lambdas |
| `OPENAI_API_KEY` | password manager, `ai` Lambda |
| `TURNSTILE_SECRET_KEY` | Turnstile dashboard, `ai` Lambda |
| Google client secret | Google console, Cognito |
| Cloudflare API token | password manager, your shell while deploying |
| Cognito tokens, presigned URLs | shell variables / browser memory only |

Before every commit: `git grep -nE '0x4AAAA[A-Za-z0-9_-]{10,}|sk-[A-Za-z0-9_-]{20,}|[0-9]{12}'`
and check any hit by eye (Turnstile keys, OpenAI keys, and 12-digit account IDs; ignore
harmless long numbers).
