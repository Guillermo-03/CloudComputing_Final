# 10: HTTP API with Cognito JWT authorizer, CORS and throttling (#117)

**Time:** about 40 minutes. **Region:** `us-east-1`. **Bills:** no at demo volume (pay per
request).

## Why
API Gateway is the **front door** of the backend (course requirement: RESTful API). It gives
us, without writing code:
- **Routing:** each `METHOD /path` goes to the `api` or `ai` Lambda.
- **Authentication at the edge:** the **JWT authorizer** checks every request's Cognito
  access token (signature against Cognito's public keys, expiry, issuer, and that
  `client_id` is our app). A bad or missing token gets `401` **before any Lambda runs**, so
  unauthenticated traffic costs us nothing and never reaches our code.
- **CORS:** the browser at `https://app.DOMAIN` may call `https://api.DOMAIN`.
- **Throttling:** caps the request rate so a runaway client can't run up Lambda and OpenAI
  costs.
- **Access logs:** one line per request for debugging and the security write-up.

We use an **HTTP API** (not a REST API): cheaper, faster, and it has a built-in JWT
authorizer. Cognito **access tokens** have no `aud` claim; HTTP API JWT authorizers accept a
match on **`aud` or `client_id`**, so access tokens work with the client ID as the audience.

## Before you start
- Guide 09: both Lambdas exist and `ping` works.
- Guide 06: user pool ID and app client ID, and a way to get `$ACCESS_TOKEN` (guide 06,
  Verify step 2).

## Steps

### A. Create the API, integrations and routes
1. Console → **API Gateway** → **Create API** → **HTTP API** → **Build**.
2. **Integrations → Add integration → Lambda** → region `us-east-1` → `ai-closet-api`.
   **Add integration** again → **Lambda** → `ai-closet-ai`.
3. **API name:** `ai-closet-http`. IP address type: IPv4 → **Next**.
4. **Configure routes:** add one row per route (Method, Resource path, Integration target):

   | Method | Path | Target |
   |---|---|---|
   | GET | `/items` | `ai-closet-api` |
   | POST | `/items` | `ai-closet-api` |
   | GET | `/items/{id}` | `ai-closet-api` |
   | PATCH | `/items/{id}` | `ai-closet-api` |
   | DELETE | `/items/{id}` | `ai-closet-api` |
   | POST | `/uploads` | `ai-closet-api` |
   | GET | `/outfits` | `ai-closet-api` |
   | PATCH | `/outfits/{id}` | `ai-closet-api` |
   | POST | `/events` | `ai-closet-api` |
   | POST | `/imports` | `ai-closet-ai` |
   | POST | `/uploads/{upload_id}/tags` | `ai-closet-ai` |
   | GET | `/weather` | `ai-closet-ai` |
   | POST | `/outfits` | `ai-closet-ai` |

   *Why explicit routes, not `ANY /{proxy+}`:* unknown paths get a gateway `404` without
   invoking anything, each route shows up separately in logs, and a catch-all would also
   capture CORS preflight `OPTIONS` requests and send them to the authorizer.
5. **Next → Stages:** keep **`$default`** with **Auto-deploy** on → **Next** → **Create**.
6. **Integrations** → open each integration → confirm **Payload format version 2.0** (the
   default for new Lambda integrations; label may be under *Advanced settings*). *Why:* our
   handlers parse the 2.0 event shape (`requestContext.authorizer.jwt.claims`).
7. Permissions: because you picked the functions in the console, API Gateway added a
   **resource-based policy** to each Lambda allowing `apigateway.amazonaws.com` to invoke it.
   Check: Lambda → function → **Configuration → Permissions → Resource-based policy
   statements**. One statement per function (or per route) is fine.
8. Tag the API: API → **Tags** (or the API details page) → `project=ai-closet`.

### B. JWT authorizer
1. API → **Authorization** → **Manage authorizers** → **Create** → type **JWT**.
2. **Name:** `cognito-jwt`.
3. **Identity source:** `$request.header.Authorization`.
4. **Issuer URL:** `https://cognito-idp.us-east-1.amazonaws.com/<user-pool-id>`
   (no trailing slash). *Why:* API Gateway fetches Cognito's signing keys from
   `<issuer>/.well-known/jwks.json` and checks the token's `iss` matches.
5. **Audience:** the **app client ID** → **Create**.
6. **Attach authorizers to routes** tab: for **each** of the 13 routes, select it → choose
   `cognito-jwt` → **Attach authorizer**. No authorization scopes needed.
   *Why every route:* every endpoint is per-user, and the Lambdas take the user's `sub` from
   the verified claims. A route without the authorizer would have no `sub`.

### C. CORS
API → **CORS** → **Configure**:
| Field | Value |
|---|---|
| Access-Control-Allow-Origin | `https://app.DOMAIN` and `http://localhost:5173` (one per line) |
| Access-Control-Allow-Headers | `authorization`, `content-type` |
| Access-Control-Allow-Methods | `GET`, `POST`, `PATCH`, `DELETE`, `OPTIONS` |
| Access-Control-Expose-Headers | `x-request-id` (lets the app show the request ID on errors) |
| Access-Control-Max-Age | `600` |
| Access-Control-Allow-Credentials | **No** (we send bearer tokens, not cookies) |

**Save**. *Why:* the browser sends a preflight `OPTIONS` before cross-origin calls with an
`Authorization` header. With CORS configured, API Gateway answers preflights **itself**,
without the authorizer or a Lambda, and **ignores** any CORS headers the Lambdas return, so
the backend shouldn't set them.

### D. Throttling
API → **Protect → Throttling** (label may differ) → stage `$default` → **Edit** default
route throttling → **Rate** `20` requests/second, **Burst** `40` → **Save**.
*Why:* far above what one demo user needs, far below what would hurt the credit or OpenAI
bill. Excess requests get `429` from the gateway. Cloudflare's per-IP rate limit (guide 12)
is the outer layer; this is the inner one.

### E. Access logs
1. CloudWatch → **Log groups** → **Create log group** → `/aws/apigateway/ai-closet-http`,
   retention **1 week**, tag `project=ai-closet` → **Create**. Copy its **ARN** (keep it out
   of notes; it contains the account ID).
2. API Gateway → API → **Monitor → Logging** → stage `$default` → **Edit** → **Access
   logging** on → **Log destination:** the log group ARN, **without** a trailing `:*` →
   **Log format:** JSON, replace the template with:
   ```json
   {"requestId":"$context.requestId","requestTime":"$context.requestTime","ip":"$context.identity.sourceIp","routeKey":"$context.routeKey","status":"$context.status","latency":"$context.responseLatency","integrationLatency":"$context.integrationLatency","authError":"$context.authorizer.error"}
   ```
   → **Save**.
3. If saving fails with a permissions error, the lab may block API Gateway from writing to
   CloudWatch Logs (it uses a service-linked role). Record it in the findings; Lambda logs
   still carry the request ID.

Note: once Cloudflare is in front (guide 11), `ip` is a Cloudflare edge address, not the
user's; Cloudflare's own logs and the `CF-Connecting-IP` header carry the real client IP.

## Record (non-secret)
- API name `ai-closet-http`, type HTTP, stage `$default` auto-deploy
- API ID `<api-id>` (public; it's in the invoke URL)
- Authorizer `cognito-jwt`: issuer `https://cognito-idp.us-east-1.amazonaws.com/<user-pool-id>`,
  audience = app client ID, attached to 13 of 13 routes
- CORS origins, methods, headers, max age 600
- Throttling: rate 20, burst 40
- Access log group `/aws/apigateway/ai-closet-http` (or "blocked by lab")

## Verify
Until guide 11 disables it, the default endpoint is
`https://<api-id>.execute-api.us-east-1.amazonaws.com`.

```sh
API=https://<api-id>.execute-api.us-east-1.amazonaws.com

# 1. No token: expect 401 {"message":"Unauthorized"} (no Lambda ran)
curl -si $API/items | head -1

# 2. Garbage token: expect 401
curl -si -H 'Authorization: Bearer abc.def.ghi' $API/items | head -1

# 3. Valid token reaches the Lambda: expect 403 {"error":{"code":"forbidden",...}} with an
#    X-Request-Id header. 403 comes from OUR code (no X-Origin-Verify yet), proving the
#    authorizer passed and the Lambda ran.
curl -si -H "Authorization: Bearer $ACCESS_TOKEN" $API/items | grep -iE '^HTTP|^x-request-id|forbidden'

# 4. Valid token + origin header (typed silently): expect 200 {"items": []}
read -rs ORIGIN_SECRET
curl -s -H "Authorization: Bearer $ACCESS_TOKEN" -H "X-Origin-Verify: $ORIGIN_SECRET" $API/items; echo
unset ORIGIN_SECRET

# 5. CORS preflight: expect 204 and access-control-allow-origin: https://app.DOMAIN
curl -si -X OPTIONS $API/items -H 'Origin: https://app.DOMAIN' \
  -H 'Access-Control-Request-Method: GET' -H 'Access-Control-Request-Headers: authorization' \
  | grep -iE '^HTTP|^access-control'

# 6. Every route has the authorizer: expect an empty list
aws apigatewayv2 get-routes --region us-east-1 --api-id <api-id> \
  --query "Items[?AuthorizationType!='JWT'].RouteKey"
```

Then CloudWatch → `/aws/apigateway/ai-closet-http` shows a JSON line per request above.

## Screenshot
1. **Routes** page showing all 13 routes with the JWT badge.
2. **Authorization** page showing `cognito-jwt` with issuer and audience.
3. Terminal with checks 1, 3 and 4 (the token and secret are in variables, so they don't
   print).
Crop out the account ID. Never screenshot a command line with a token pasted in it.

## Secrets check
- Access tokens and the origin secret stay in shell variables (`read -rs`), never typed into
  a command line or committed.
- The pool ID, client ID and API ID are public.
