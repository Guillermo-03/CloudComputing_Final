# 09: The `api` and `ai` Lambdas, and the first migration (#116)

**Time:** about 45 minutes. **Region:** `us-east-1`. **Bills:** no while idle (free tier
covers the demo).

## Why
All backend logic runs in **two Lambda functions** (course requirement: serverless compute,
created by hand):

| Function | Network | Why there |
|---|---|---|
| `ai-closet-api` | **Inside** the VPC (private subnets, `sg-lambda`) | Only thing that talks to RDS. Reaches Secrets Manager and S3 through the VPC endpoints, never the internet |
| `ai-closet-ai` | **Outside** the VPC | Needs the internet (OpenAI, Open-Meteo, store pages). Never touches the DB: it invokes `api` with an internal event |

That split is how we avoid a NAT Gateway. The `api` dispatcher only accepts an internal
event when there's **no** `requestContext`, so nobody can reach the internal actions through
API Gateway.

**IAM:** the Learner Lab blocks creating roles, so both functions use the existing
**`LabRole`**. It's far broader than needed. **Production would give each function its own
least-privilege role**: `api` gets `secretsmanager:GetSecretValue` on one secret, S3
`GetObject`/`PutObject`/`DeleteObject` on `uploads/*`, and the VPC ENI permissions; `ai`
gets `lambda:InvokeFunction` on `api` and S3 on `uploads/*`. Say this in the demo.

## Before you start
- Guides 02 (VPC, `sg-lambda`), 03 (RDS available, secret name and endpoint recorded),
  05 (Turnstile secret), 08 (photo bucket).
- The backend code for both handlers is merged, and `cd backend && ./build.sh` produced
  `backend/dist/api.zip` and `backend/dist/ai.zip`.
- An OpenAI API key. In the OpenAI dashboard, create it in a project with a **monthly
  budget/usage limit** (a few dollars) so a bug can't drain your card.
- The origin secret, generated locally once and kept in a password manager (guide 11 puts
  the same value in Cloudflare):
  ```sh
  openssl rand -hex 32
  ```
- RDS is **started** (status Available).

## Steps

### A. `ai-closet-api`
1. Console → **Lambda** → **Create function** → **Author from scratch**.
2. **Function name:** `ai-closet-api`. **Runtime:** **Python 3.13**. **Architecture:**
   **x86_64**. *Why x86_64:* `build.sh` downloads `manylinux2014_x86_64` wheels (the
   `pg8000` driver's dependencies); an arm64 function would fail to import them.
3. **Permissions → Change default execution role → Use an existing role → `LabRole`**.
4. **Advanced settings → Enable VPC**: VPC `ai-closet-vpc`, **Subnets:** both private
   subnets, **Security groups:** `sg-lambda` only. (Leave IPv6 off.)
5. **Tags:** `project=ai-closet` (may be under Advanced settings; else add after creation
   in **Configuration → Tags**) → **Create function**. State shows *Pending* for a minute
   while Lambda sets up the VPC network interfaces.
6. **Code** tab → **Upload from → .zip file** → `backend/dist/api.zip` → **Save**.
7. **Code** tab → **Runtime settings → Edit** → **Handler:**
   `functions.api.handler.handler` → **Save**.
8. **Configuration → General configuration → Edit** → **Memory** `512` MB, **Timeout**
   `0 min 15 sec` → **Save**. *Why:* Lambda CPU scales with memory; 512 MB keeps cold starts
   with TLS to Secrets Manager and Postgres reasonable. 15 s caps a stuck DB call well
   under API Gateway's 30 s limit.
9. **Configuration → Environment variables → Edit → Add**:

   | Key | Value |
   |---|---|
   | `DB_SECRET_NAME` | the RDS secret **name**, `rds!db-…` |
   | `DB_HOST` | the RDS endpoint hostname |
   | `DB_NAME` | `closet` |
   | `PHOTO_BUCKET` | `ai-closet-photos-<random>` |
   | `ORIGIN_VERIFY_SECRET` | the `openssl rand -hex 32` value |

   **Never** set `ALLOW_MISSING_ORIGIN_SECRET` in the cloud; it's for local tests only.

### B. `ai-closet-ai`
1. **Create function** → `ai-closet-ai`, Python 3.13, x86_64, **existing role `LabRole`**,
   **no VPC** (leave *Enable VPC* unticked), tag `project=ai-closet` → **Create**.
2. Upload `backend/dist/ai.zip`. **Handler:** `functions.ai.handler.handler`.
3. **General configuration:** **Memory** `1024` MB, **Timeout** `0 min 29 sec`.
   *Why:* vision calls and page parsing are the slow path; more memory means more CPU and
   network. 29 s is just under API Gateway's 30 s integration limit, so the Lambda times out
   cleanly before the gateway does.
4. **Environment variables:**

   | Key | Value |
   |---|---|
   | `PHOTO_BUCKET` | `ai-closet-photos-<random>` |
   | `API_FUNCTION_NAME` | `ai-closet-api` |
   | `OPENAI_API_KEY` | your OpenAI key |
   | `OPENAI_MODEL` | a current small, **vision-capable** model ID from https://platform.openai.com/docs/models (copy the exact ID; record it) |
   | `AI_DISABLED` | `false` (set `true` to switch off every LLM call instantly: the kill switch) |
   | `TURNSTILE_SECRET_KEY` | the Turnstile secret from guide 05 |
   | `ORIGIN_VERIFY_SECRET` | the **same** value as on `api` |

**About secrets in env vars.** Lambda encrypts environment variables at rest, but anyone
who can open this function in the Console (or call `GetFunctionConfiguration`) sees them in
plain text. Production would keep `OPENAI_API_KEY`, `TURNSTILE_SECRET_KEY` and
`ORIGIN_VERIFY_SECRET` in Secrets Manager (or SSM Parameter Store) and store only the
**name** in the env var, the way `DB_SECRET_NAME` already works. For the lab, plain env vars
are an accepted, documented shortcut: the account has one user, and `ai` sits outside the VPC
so it could reach Secrets Manager easily later.

### C. Log retention
CloudWatch → **Log groups** → `/aws/lambda/ai-closet-api` (it appears after the first run)
→ **Actions → Edit retention setting** → **1 week**. Same for `/aws/lambda/ai-closet-ai`.
*Why:* logs otherwise keep forever and bill for storage.

### D. Run the migration and ping
1. `ai-closet-api` → **Test** tab → **Create new event** → name `migrate` → JSON:
   ```json
   {"internal": true, "action": "migrate", "payload": {}, "request_id": "manual-1"}
   ```
   → **Save** → **Test**.
   Expect `{"ok": true, "data": {"applied": ["001_core.sql", …]}}`. Running it again returns
   an empty `applied` list (already applied: migrations are idempotent).
2. New event `ping`:
   ```json
   {"internal": true, "action": "ping", "payload": {}, "request_id": "manual-2"}
   ```
   Expect `{"ok": true, "data": {"ok": true, "db_version": "PostgreSQL 16.…"}}`.

**This one test proves three things:** `api` read its secret through the Secrets Manager
endpoint (no internet route exists), connected to RDS inside the VPC, and the schema exists.

If it fails, check in this order (routing and config before network theories):
1. Handler name and env var spelling (`DB_SECRET_NAME`, `DB_HOST`, `DB_NAME`).
2. **Timeout after 15 s on the secret call:** endpoint not *Available*, private DNS off,
   `sg-endpoint` missing 443 from `sg-lambda`, or VPC DNS settings off (guide 02).
3. **Timeout on connect:** `sg-rds` missing 5432 from `sg-lambda`, or RDS stopped.
4. **Auth failure:** wrong secret name, or the DB name isn't `closet` (guide 03's *Initial
   database name*).
5. `AccessDenied`: LabRole lacks a permission; record it in the findings.

### E. Ping from `ai` to `api`
This proves `ai` (outside the VPC) can invoke `api` with LabRole.
- If the `ai` handler supports a test event that calls `api`'s `ping` (check
  `backend/README.md` once the handler is merged), run it from `ai-closet-ai` → **Test**.
  Expect the same `db_version`.
- Otherwise, the end-to-end proof is `POST /outfits` after guide 10: `ai` calls
  `list_available_items` on `api`. A `200` (even with `outfits: []`) proves the path.

## Record (non-secret)
- Function names, runtime Python 3.13, x86_64, role LabRole
- `api`: VPC `ai-closet-vpc`, 2 private subnets, `sg-lambda`, 512 MB, 15 s
- `ai`: no VPC, 1024 MB, 29 s, `OPENAI_MODEL` = `<model-id>`
- Env var **names** set on each (not values)
- `migrate` result (`applied` list) and the `db_version` string from `ping`

## Verify
```sh
# Config without env var values (read-only). Never run get-function-configuration
# without --query: it prints every secret.
for f in ai-closet-api ai-closet-ai; do
  aws lambda get-function-configuration --region us-east-1 --function-name $f \
    --query '{name:FunctionName,runtime:Runtime,arch:Architectures,handler:Handler,mem:MemorySize,timeout:Timeout,vpcSubnets:length(VpcConfig.SubnetIds||`[]`),envNames:keys(Environment.Variables)}'
done
# expect api: vpcSubnets 2; ai: vpcSubnets 0; envNames list only

# Ping via the CLI (same as the Console test; read-only)
aws lambda invoke --region us-east-1 --function-name ai-closet-api \
  --cli-binary-format raw-in-base64-out \
  --payload '{"internal":true,"action":"ping","payload":{},"request_id":"cli-1"}' /dev/stdout
```

The `vector` extension (#116 acceptance): there's no SQL client inside the VPC, so the
proof has to come from the Lambda. If `001_core.sql` runs `CREATE EXTENSION IF NOT EXISTS
vector`, a successful `migrate` means it exists; better, ask for `ping` to also return the
installed extensions (`SELECT extname FROM pg_extension`) and record that line.

## Screenshot
1. `ai-closet-api` **Test** result for `ping` showing `db_version`.
2. `ai-closet-api` **Configuration → VPC** showing the two private subnets and `sg-lambda`.
3. **Configuration → Environment variables** for each function **only with values hidden**:
   take it before typing values, or crop the Value column completely.
Crop out the account ID and any ARN (function ARNs contain it).

## Secrets check
- `OPENAI_API_KEY`, `TURNSTILE_SECRET_KEY`, `ORIGIN_VERIFY_SECRET`: only in Lambda config and
  your password manager.
- `get-function-configuration` only with `--query` that drops the values.
- The zips are git-ignored (`*.zip`) and `build.sh` refuses to package `.env` or `.pem`.
