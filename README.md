# AI Closet

### Snap your clothes. Let AI sort them. Never ask "what do I wear?" again.

![React](https://img.shields.io/badge/React-20232A?style=flat-square&logo=react&logoColor=61DAFB)
![Vite](https://img.shields.io/badge/Vite-646CFF?style=flat-square&logo=vite&logoColor=white)
![Python](https://img.shields.io/badge/Python-3776AB?style=flat-square&logo=python&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?style=flat-square&logo=postgresql&logoColor=white)
![AWS](https://img.shields.io/badge/AWS-232F3E?style=flat-square)
![Cloudflare](https://img.shields.io/badge/Cloudflare-F38020?style=flat-square&logo=cloudflare&logoColor=white)
![OpenAI](https://img.shields.io/badge/OpenAI-412991?style=flat-square)

**Live:** https://app.guillermoeuqor.shop · **API:** https://api.guillermoeuqor.shop

[Features](#features) · [Architecture](#architecture) · [Requirements and evidence](#course-requirements-and-evidence) · [Security](#security) · [Run it locally](#run-it-locally) · [Future work](#future-work)

---

## What is it?

AI Closet is a single-page app for your wardrobe. Paste a product link or take a photo of
a piece, and AI fills in its name, category and colors. Then it builds outfits for
today's weather from clothes **you already own**.

It is also a cloud project: every tier was **built by hand in the AWS and Cloudflare
consoles**, with no Amplify and no other PaaS. The step-by-step guides are in
[`cloud/`](cloud/).

## Features

| Feature | What it does |
|---|---|
| **Link import** | Paste a product page; the server fetches it safely and fills in the piece |
| **Photo tagging** | Photos are resized in the browser (location data removed), uploaded straight to a private S3 bucket, then tagged by an OpenAI vision model |
| **Review before saving** | Fix the name, category or colors before anything is saved; warmth and formality are set by the AI |
| **Closet** | Filter by category; mark pieces Ready, Laundry or Away (only Ready pieces are suggested) |
| **Today's outfits** | Live weather (Open-Meteo) plus an LLM pick of complete outfits, each with a reason |
| **Always an answer** | If the AI is down or switched off, outfits are matched by warmth instead |
| **Saved outfits and feedback** | Save, mark as worn, or reject a look |
| **Light and dark themes** | Burgundy and beige palette, following the system setting or a toggle |

## Architecture

```mermaid
flowchart LR
    U["Browser: React SPA"] --> CF["Cloudflare: DNS, CDN, TLS, WAF, rate limit"]
    CF --> WEB["S3 static website: app."]
    CF --> GW["API Gateway HTTP API: api., JWT authorizer"]
    U <--> COG["Cognito managed login: email + MFA, Google"]
    U --> PH[("S3 photos: private, presigned")]
    GW --> API["api Lambda: inside VPC"]
    GW --> AI["ai Lambda: outside VPC"]
    AI -- "invoke (internal)" --> API
    API --> SM["Secrets Manager: VPC endpoint"]
    API --> DB[("RDS PostgreSQL + pgvector: private subnets")]
    AI --> OAI["OpenAI"]
    AI --> MET["Open-Meteo"]
    AI --> TS["Turnstile siteverify"]
```

| Tier | Choice | Job |
|---|---|---|
| Frontend | React + Vite, S3 static website | Single-page app (one `index.html`, one bundle) |
| Edge | Cloudflare | DNS, CDN, HTTPS-only, TLS 1.2+, HSTS, WAF, rate limiting, Turnstile |
| Auth | Cognito | Managed login: email/password with required MFA, and Google (OIDC). Authorization code + PKCE, written by hand |
| API | API Gateway HTTP API | 13 REST routes, Cognito JWT authorizer on every route, CORS, throttling |
| Compute | Lambda, Python 3.13 | `api` (database, uploads) and `ai` (OpenAI, weather, link import) |
| Database | RDS PostgreSQL + pgvector | Private, encrypted; credentials in Secrets Manager |
| Storage | S3 | Private photo bucket; browser uploads with presigned POST |
| ML | OpenAI `gpt-4.1-mini` | Photo tagging (vision), link tagging, outfit picks (strict JSON schema) |

### Design choices

- **No NAT Gateway.** The `api` Lambda sits in private subnets with no internet route and
  reaches Secrets Manager and S3 through VPC endpoints. The `ai` Lambda needs the internet,
  so it runs outside the VPC and never touches the database: it invokes `api` with an
  internal event that API Gateway can't send.
- **Requests must come through Cloudflare.** Cloudflare adds a secret `X-Origin-Verify`
  header; both Lambdas reject requests without it.
- **The AI is checked, never trusted.** Model output must match a strict JSON schema, and
  every outfit is validated against the user's real closet before it's shown. Any failure
  falls back to warmth matching.
- **Kill switch.** `AI_DISABLED=true` on the `ai` Lambda stops every model call at once.
- **DNS on Cloudflare, not Route 53**, because the Cloudflare proxy gives CDN, TLS, DDoS
  protection, WAF and rate limiting in one layer in front of both S3 and API Gateway.

## Course requirements and evidence

Checks were run against the live site on 2026-12-06.

| Requirement | How it's met | Evidence |
|---|---|---|
| Original SPA, production-ready | React SPA; screens switch in the browser, only JSON is fetched after load | https://app.guillermoeuqor.shop |
| No PaaS | Every tier wired by hand; no Amplify JS (PKCE in [`frontend/src/auth/pkce.js`](frontend/src/auth/pkce.js)) | [`cloud/`](cloud/) guides; `package.json` |
| Frontend on object storage | S3 static website bucket, readable only from Cloudflare IP ranges | Direct S3 website URL → **403** |
| Custom domain via DNS | Cloudflare zone; proxied `app` and `api` CNAMEs | `dig +short api.guillermoeuqor.shop` → Cloudflare IPs |
| CDN + TLS + HTTPS-only | Cloudflare proxy, Always Use HTTPS, HSTS 6 months, minimum TLS 1.2 | `curl -I http://app.guillermoeuqor.shop` → **301** to https; `strict-transport-security: max-age=15552000`; TLS 1.1 refused |
| End-to-end TLS on the API | ACM certificate on an API Gateway custom domain; Cloudflare Full (strict) | Origin certificate `CN=api.guillermoeuqor.shop`, issued by Amazon; default `execute-api` endpoint disabled (→ **404**) |
| L3/4 + L7 protection | Cloudflare DDoS (always on), managed WAF ruleset, per-IP rate limit on `api.`, API Gateway throttling (20 rps, burst 40) | Burst of 150 parallel requests to `api.` → 101 answered **429** by Cloudflare |
| Turnstile | Widget on link import and outfit generation; token verified server-side in the `ai` Lambda | Server-side check in `backend/ai_core/turnstile.py`; tokens are single-use (live rejection to capture) |
| Cognito + third-party OIDC | Managed login with email/password (MFA required) and Google | Both sign-in methods work live; both users in the pool |
| API Gateway + Lambda, REST | HTTP API, 13 resource routes, JWT authorizer on all of them | `curl https://api.guillermoeuqor.shop/items` → **401**; unknown route → **404** |
| Managed relational DB | RDS PostgreSQL 18 with pgvector, private subnets, not publicly accessible | `ping` test event → `db_version` and `extensions: [plpgsql, vector]` |
| External ML API as a core feature | OpenAI for photo tagging, link tagging and outfit picks | `llm_call` log lines in CloudWatch with model, tokens and cost |
| Private photos | Private bucket, presigned upload and view URLs scoped to the user's prefix | Bucket URL without a signature → **403** |
| Per-user data | Every query filters by the JWT `sub` | Cross-user tests in `backend/tests` |

## Security

- **Identity:** Cognito access tokens are checked by API Gateway before any code runs;
  passwords and MFA codes are typed on AWS's page, never in our app.
- **Per-user scoping:** every database query filters by the signed-in user's `sub`;
  another user's item returns 404.
- **Private data tier:** RDS has no public address; only `sg-lambda` can reach it.
- **No side doors:** the origin-secret header blocks requests that skip Cloudflare.
- **Bots and cost:** Turnstile on the two paid endpoints, Cloudflare rate limit, API
  Gateway throttling, an OpenAI monthly budget and the `AI_DISABLED` kill switch.
- **Safe link import:** the fetcher blocks private and metadata IP addresses, including
  after redirects (SSRF protection).
- **Secrets:** the RDS password lives in Secrets Manager; API keys only in Lambda
  configuration. Nothing secret is in this repo.

**Learner Lab limits (documented, not hidden):** every function uses the shared `LabRole`
because creating roles is blocked; production would give each Lambda its own
least-privilege role. The photo bucket's lifecycle rule and object metadata edits were
also unavailable.

## Project layout

```
CloudComputing_Final/
├── cloud/       one Console guide per tier (01 to 13), plus policies
├── backend/     ai_core/ (LLM, fetcher, weather), functions/api, functions/ai, db/, tests/
├── frontend/    React + Vite app
└── docs/        API reference
```

## Run it locally

| Area | Setup | Test | Build |
|---|---|---|---|
| Backend | `cd backend && make venv && make db-up` | `make test` | `./build.sh` (makes `dist/api.zip`, `dist/ai.zip`) |
| Frontend | `cd frontend && npm ci` | `npm test -- --run` | `npm run build` |

The frontend runs in mock mode by default (`npm run dev`): fake sign-in and a seeded
closet, with no cloud needed. Production values go in a git-ignored
`frontend/.env.production.local` (see `frontend/.env.example`).

**Deploying a change:** rebuild, upload `frontend/dist/` to the `app.` bucket and purge
the Cloudflare cache; for the backend, upload the new zip in the Lambda console.

## Future work

- **Virtual try-on:** isolate each garment from product photos, then compose the outfit or
  generate an avatar in an async SQS → Lambda → S3 pipeline (image models take longer than
  API Gateway's 29-second limit).
- **Similar pieces:** pgvector is installed; store embeddings to find look-alikes.
- **Least-privilege IAM:** one role per Lambda once outside the Learner Lab.
- **Passkeys** in Cognito, and linking accounts that use one email for both Google and a
  password.
- **One-command deploy:** `frontend/deploy.sh` with `aws s3 sync` and a cache purge.

---

**Built for CS 686 Cloud Computing at the University of San Francisco**
