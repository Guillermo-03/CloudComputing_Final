# 11: `api.DOMAIN` with ACM, Full (strict) and an origin secret (#118)

**Time:** about 40 minutes (plus a few minutes for the certificate). **Region:**
`us-east-1`. **Bills:** no (public ACM certificates and custom domains are free).

## Why
Clients must reach the API **only through Cloudflare**, with **TLS on both legs**:

1. **ACM certificate for `api.DOMAIN`** on an API Gateway **custom domain**. API Gateway
   then presents a valid certificate for our hostname, so Cloudflare can use **Full
   (strict)**: it encrypts to the origin *and verifies* the origin certificate. That's real
   end-to-end TLS, unlike `app`'s Flexible.
2. **Proxied CNAME** `api` → the custom domain's target. Requests go through Cloudflare's
   WAF, DDoS protection and rate limiting (guide 12).
3. **Closing the side doors:**
   - **Disable the default `execute-api` endpoint**, so the API answers only on the custom
     domain.
   - The custom domain's target hostname (`d-xxxx.execute-api…`) is still reachable if
     someone finds it. So a Cloudflare **Transform Rule** adds a secret header,
     `X-Origin-Verify`, to every request it forwards, and both Lambdas reject requests
     without the right value (`403 forbidden`; the check is already in `ai_core/httpkit.py`).
     Only Cloudflare knows the value.

## Before you start
- Guide 10 works through the default endpoint (checks 1 to 4 pass).
- Guide 04 set the zone SSL mode to **Full (strict)**.
- The origin secret from guide 09 (already in both Lambdas' `ORIGIN_VERIFY_SECRET`).

## Steps

### A. ACM certificate
1. Console → **Certificate Manager** → check the region is **`us-east-1`** (a regional API
   needs the cert in its own region) → **Request** → **Request a public certificate** →
   **Next**.
2. **Fully qualified domain name:** `api.DOMAIN`. **Validation method:** **DNS
   validation**. **Key algorithm:** RSA 2048. Tag `project=ai-closet` → **Request**.
3. Open the certificate → **Domains** section: copy the **CNAME name** (like
   `_a1b2c3….api.DOMAIN.`) and **CNAME value** (like `_d4e5f6….acm-validations.aws.`).
4. Cloudflare → **DNS → Records → Add record**: **Type** CNAME, **Name**: the CNAME name
   *without* the trailing `.DOMAIN.` (e.g. `_a1b2c3….api`; Cloudflare appends the zone),
   **Target**: the CNAME value (trailing dot optional), **Proxy status: DNS only** (grey
   cloud) → **Save**.
   *Why grey:* ACM must see the record exactly as written; a proxied record would answer
   with Cloudflare's address instead of the CNAME.
5. Wait until the certificate status is **Issued** (usually a few minutes). **Leave the
   record in place**: ACM re-checks it to renew automatically.

### B. API Gateway custom domain
1. API Gateway → **Custom domain names** → **Create**.
2. **Domain name:** `api.DOMAIN`. (If asked, *Public*.)
3. **API endpoint type:** **Regional**. *Why:* Cloudflare is already our global edge;
   *Edge-optimized* would put CloudFront in front of Cloudflare, adding a hop and needing a
   different cert setup.
4. **Minimum TLS version:** **TLS 1.2** (or the newest TLS 1.2 security policy offered).
5. **ACM certificate:** the `api.DOMAIN` cert. If a **routing mode** option appears, keep
   **API mappings only**. Tag `project=ai-closet` → **Create domain name**.
6. On the domain's page, copy the **API Gateway domain name**:
   `d-xxxxxxxxxx.execute-api.us-east-1.amazonaws.com`.
7. **API mappings** tab → **Configure API mappings** → **Add new mapping** → API
   `ai-closet-http`, Stage `$default`, Path **empty** → **Save**.

### C. Cloudflare DNS
1. Cloudflare → **DNS → Records → Add record**: **Type** CNAME, **Name** `api`, **Target**
   `d-xxxxxxxxxx.execute-api.us-east-1.amazonaws.com`, **Proxied** (orange) → **Save**.
2. No Configuration Rule for `api`: it uses the zone default **Full (strict)**.

### D. Transform Rule: the origin secret
1. Cloudflare → **Rules → Transform Rules** → **Modify Request Header** tab → **Create
   rule** (newer dashboards: **Rules → Overview → Create rule → Request Header Transform
   Rule**; the label may differ).
2. **Rule name:** `api origin verify`.
3. **If incoming requests match:** Custom filter expression → **Hostname** **equals**
   `api.DOMAIN`.
4. **Then:** **Set static** → **Header name** `X-Origin-Verify` → **Value**: paste the
   origin secret → **Deploy**.

*Why it's acceptable to keep the value in Cloudflare:* only people with access to this
Cloudflare account see it. To **rotate**, generate a new value, update both Lambdas' env
var and the rule within a minute of each other.

### E. Test, then disable the default endpoint
1. Run Verify checks 1 and 2 below through `https://api.DOMAIN` first.
2. API Gateway → `ai-closet-http` → the API details page → **Edit** (API settings) →
   **Default endpoint: Disabled** → **Save**. The label may differ slightly.
3. If the old `execute-api` URL still answers after a few minutes, trigger a deployment
   (**Deploy → Stages → `$default`**, or make any small change; auto-deploy redeploys).
4. Point the frontend at the API: `VITE_API_BASE_URL=https://api.DOMAIN` in
   `.env.production.local`, rebuild and redeploy (guide 04, section G).

## Record (non-secret)
- ACM cert for `api.DOMAIN`: DNS-validated, status Issued, validation CNAME kept (grey)
- Custom domain: Regional, TLS 1.2, mapping → `ai-closet-http` `$default`, empty path
- API Gateway domain target `d-xxxxxxxxxx.execute-api.us-east-1.amazonaws.com`
- Cloudflare: `api` proxied CNAME, SSL Full (strict), Transform Rule `api origin verify`
  (record the header **name** only)
- Default execute-api endpoint: disabled

## Verify
```sh
# 1. Through Cloudflare without a token: expect 401, plus server: cloudflare and cf-ray
curl -si https://api.DOMAIN/items | grep -iE '^HTTP|^server|^cf-ray'

# 2. Through Cloudflare with a token: expect 200 {"items": [...]}
#    (Cloudflare adds X-Origin-Verify for you)
curl -s -H "Authorization: Bearer $ACCESS_TOKEN" https://api.DOMAIN/items; echo

# 3. Default endpoint is off: expect a 403 or 404 error message (or a connection error),
#    never the 401 you saw in guide 10
curl -si https://<api-id>.execute-api.us-east-1.amazonaws.com/items | head -1

# 4. Bypassing Cloudflare: connect straight to the custom-domain target with the right
#    hostname. Expect 403 {"error":{"code":"forbidden",...}} from our Lambda.
#    (Without a token you'd get 401 instead: the authorizer runs before the Lambda.)
curl -si --connect-to api.DOMAIN:443:d-xxxxxxxxxx.execute-api.us-east-1.amazonaws.com:443 \
  -H "Authorization: Bearer $ACCESS_TOKEN" https://api.DOMAIN/items | grep -iE '^HTTP|forbidden'

# 5. Origin certificate is valid for api.DOMAIN (what Full (strict) checks)
openssl s_client -connect d-xxxxxxxxxx.execute-api.us-east-1.amazonaws.com:443 \
  -servername api.DOMAIN </dev/null 2>/dev/null | openssl x509 -noout -subject -issuer

# 6. DNS answers with Cloudflare addresses, not AWS ones
dig +short api.DOMAIN
```

7. In the browser: `https://app.DOMAIN` → sign in → the closet loads, and DevTools →
   Network shows calls to `https://api.DOMAIN` with status 200.

## Screenshot
1. Terminal with checks 1, 3 and 4 side by side (the "only through Cloudflare" evidence).
2. API Gateway custom domain page showing Regional, TLS 1.2 and the mapping.
3. Cloudflare Transform Rule list showing `api origin verify` (**not** the edit page with
   the value; if it's visible, crop it out).
Crop out the account ID and Cloudflare account email.

## Secrets check
- The origin secret lives in: your password manager, the Transform Rule, and two Lambda
  env vars. Nowhere else.
- Never commit or paste the `openssl rand` output; never screenshot the rule's value.
