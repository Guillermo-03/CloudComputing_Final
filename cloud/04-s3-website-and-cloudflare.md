# 04: SPA on S3 website hosting, served through Cloudflare (#101, #102)

**Time:** about 45 minutes. **Region:** `us-east-1`. **Bills while idle:** no (pennies of
S3 storage).

## Why
The React app is just static files, so S3 **static website hosting** serves it with no
servers (course requirement: frontend tier, wired by hand, no Amplify). Cloudflare sits in
front and adds the custom domain, HTTPS, CDN caching and the WAF.

Two design facts drive every setting below:

1. **S3 website endpoints speak HTTP only.** So Cloudflare talks to S3 over HTTP for this
   one hostname (**Flexible** SSL), while the zone default stays **Full (strict)** for
   everything else, including the API. The browser-to-Cloudflare leg is always HTTPS. The
   app bundle is public code with no secrets, and tokens only go to `api.DOMAIN`, which is
   end-to-end TLS, so this trade-off is acceptable.
2. **Only Cloudflare may read the bucket.** The bucket policy allows `s3:GetObject` only
   from Cloudflare's published IP ranges. Hitting the S3 website URL directly returns 403, so
   no one can skip the CDN and WAF.

The bucket is named exactly `app.DOMAIN` because the S3 website endpoint picks the bucket
from the HTTP `Host` header, and Cloudflare forwards `Host: app.DOMAIN`.

## Before you start
- Guide 01: the Cloudflare zone is **Active**.
- `cloud/policies/app-bucket-policy.json` is in the repo.
- For the real app (not the placeholder): `frontend/` builds with `npm run build`.

## Steps

### A. Create the bucket (#101)
1. Console → **S3** → **Create bucket**.
2. **Bucket type:** General purpose. **Name:** `app.DOMAIN` (your real domain, e.g.
   `app.example.com`).
3. **Object Ownership:** **ACLs disabled (recommended)**. *Why:* access is controlled only
   by the bucket policy, one place to reason about.
4. **Block Public Access:** leave all four boxes **on** for now (step B4 explains when to
   change two of them).
5. **Versioning:** off. **Default encryption:** **SSE-S3**. **Tags:** `project=ai-closet`.
6. **Create bucket**.

### B. Website hosting and policy (#101)
1. Open the bucket → **Properties** → scroll to **Static website hosting** → **Edit**.
2. **Enable** → **Host a static website** → Index document `index.html` → Error document
   `index.html` → **Save changes**.
   *Why the error doc is `index.html`:* the app uses **hash routing** (`/#/closet`), so the
   browser only ever asks S3 for `/`. The error document is a fallback: a mistyped path still
   loads the app instead of an S3 XML error. (S3 sends that fallback with status 404; that's
   expected.)
3. Copy the **Bucket website endpoint** at the bottom of Properties:
   `http://app.DOMAIN.s3-website-us-east-1.amazonaws.com`.
4. **Permissions** → **Bucket policy** → **Edit** → paste
   `cloud/policies/app-bucket-policy.json` with `DOMAIN` replaced → **Save changes**.
   - If the save is **refused** because Block Public Access blocks public policies: S3
     may count the policy as "public" because some Cloudflare IPv6 ranges are wide (for
     example a `/29`). Then **Permissions → Block public access → Edit**, untick only the
     two **bucket policy** boxes ("...new public bucket or access point policies" and
     "...any public bucket or access point policies"; the labels may differ slightly), keep
     the two **ACL** boxes ticked, save, and paste the policy again.
   - *Why it's still safe:* the policy allows only `GetObject` (no list, no write) and only
     from Cloudflare's IPs.
5. Cloudflare changes its IP list rarely. If it does, update the JSON from
   https://www.cloudflare.com/ips/ and re-paste.

### C. Placeholder page (#101)
1. On your laptop create `index.html` containing `<h1>AI Closet: coming soon</h1>`.
2. Bucket → **Objects** → **Upload** → **Add files** → `index.html` → **Upload**.

### D. Cloudflare DNS record (#102)
1. dash.cloudflare.com → your zone → **DNS** → **Records** → **Add record**.
2. **Type** `CNAME`, **Name** `app`, **Target**
   `app.DOMAIN.s3-website-us-east-1.amazonaws.com` (no `http://`), **Proxy status**
   **Proxied** (orange cloud), TTL Auto → **Save**.
   *Why proxied:* traffic must flow through Cloudflare so the cache, TLS and WAF apply and
   the request arrives from a Cloudflare IP that the bucket policy allows.

### E. TLS settings (#102)
1. **SSL/TLS → Overview**: set the encryption mode to **Full (strict)**. If the zone shows
   an *Automatic* mode, choose **Custom** (or *Configure*) first, then Full (strict); the
   label may differ slightly. *Why:* Cloudflare checks the origin's certificate for every
   hostname that doesn't override it, which is what the API needs.
2. **Rules → Configuration Rules** (in newer dashboards: **Rules → Overview → Create rule →
   Configuration Rule**) → **Create rule**:
   - Name `app flexible ssl`
   - **If incoming requests match:** Custom filter expression → Field **Hostname**,
     Operator **equals**, Value `app.DOMAIN`
   - **Then:** **SSL** → **Flexible** → **Deploy**.
   *Why a rule, not the zone setting:* only `app` needs Flexible; changing the zone would
   downgrade `api` too.
3. **SSL/TLS → Edge Certificates**:
   - **Always Use HTTPS:** on. *Why:* any `http://` request gets a 301 to `https://`.
   - **Minimum TLS Version:** **TLS 1.2**. *Why:* TLS 1.0 and 1.1 are deprecated.
   - **Automatic HTTPS Rewrites:** on.
   - **HTTP Strict Transport Security (HSTS):** **Enable HSTS** → read the warning →
     **Max-Age** 6 months, **Apply to subdomains** off, **Preload** off, **No-Sniff** on →
     Save. *Why:* the browser remembers to use HTTPS only, which blocks downgrade attacks.
     Preload and subdomains are off because HSTS is sticky in browsers and hard to undo
     during a class project.
   - The **Edge Certificate** list should show a Universal certificate covering `DOMAIN` and
     `*.DOMAIN` (status Active). That's the cert browsers see for `app` and `api`.

### F. Cache rules (#102)
**Caching → Cache Rules** (or **Rules → Cache Rules**) → **Create rule**, three times. Use
**Edit expression** and paste the expression with `DOMAIN` replaced.

| Name | Expression | Then |
|---|---|---|
| `api bypass` | `(http.host eq "api.DOMAIN")` | **Bypass cache** |
| `app index no cache` | `(http.host eq "app.DOMAIN" and http.request.uri.path in {"/" "/index.html"})` | **Bypass cache** |
| `app hashed assets` | `(http.host eq "app.DOMAIN" and starts_with(http.request.uri.path, "/assets/"))` | **Eligible for cache**; **Edge TTL**: ignore cache-control header, use the longest offered (1 year if listed); **Browser TTL**: override origin, 1 year |

*Why:* Vite puts a content hash in every asset file name (`index-3f9a1c.js`), so a file
never changes once published and can be cached for a year. `index.html` keeps the same name
but points to new hashes on each deploy, so it must never be stale. API responses are
per-user and must never be cached at the edge.

### G. Deploy the real frontend (#102)
1. Build: `cd frontend && npm ci && npm run build`. Output goes to `frontend/dist/`.
   Production values come from a git-ignored `.env.production.local` (see `CHECKLIST.md`).
2. **Console upload:** bucket → **Objects** → **Upload** → drag the **contents** of `dist/`
   (`index.html` and the `assets/` folder), not the `dist` folder itself → **Upload**.
3. Select `index.html` → **Actions → Edit metadata** → **Add metadata** → Type **System
   defined**, Key **Cache-Control**, Value `no-cache` → **Save changes**.
   *Why:* belt and braces with the bypass rule; browsers revalidate `index.html` every time.
4. **Or the script:** a later PR adds `frontend/deploy.sh` (build, `aws s3 sync --delete`,
   cache headers, purge). It needs the lab's AWS credentials from **AWS Details** (they
   expire with the session) plus `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ZONE_ID` in your
   shell environment, never in a file in the repo. Create the token at **My Profile → API
   Tokens → Create Token → Custom token**: permission **Zone → Cache Purge → Purge**, zone
   resources **Include → Specific zone → DOMAIN**. That token can purge cache and nothing
   else.
5. **Purge:** Cloudflare → **Caching → Configuration → Purge Cache** → **Custom Purge** →
   URLs `https://app.DOMAIN/` and `https://app.DOMAIN/index.html` (or **Purge Everything**).

## Record (non-secret)
- Bucket: `app.DOMAIN`
- Website endpoint: `app.DOMAIN.s3-website-us-east-1.amazonaws.com`
- Whether you had to untick the two policy-related Block Public Access boxes
- Cloudflare: SSL mode Full (strict), Configuration Rule `app flexible ssl`, HSTS max-age
- Cache rule names and TTLs

## Verify
```sh
# 1. Direct S3 website access is blocked (#101): expect 403
curl -sI http://app.DOMAIN.s3-website-us-east-1.amazonaws.com | head -1

# 2. HTTP redirects to HTTPS (#102): expect 301 and Location: https://app.DOMAIN/
curl -sI http://app.DOMAIN | grep -iE '^HTTP|^location'

# 3. HTTPS works through Cloudflare (#102): expect 200, server: cloudflare, a cf-ray header
curl -sI https://app.DOMAIN | grep -iE '^HTTP|^server|^cf-ray|^cf-cache-status|^strict-transport'

# 4. TLS 1.1 is refused: expect a handshake error
curl -sI --tlsv1.1 --tls-max 1.1 https://app.DOMAIN

# 5. Assets are cached: run twice, the second shows cf-cache-status: HIT
curl -sI https://app.DOMAIN/assets/<a-real-file-from-dist>.js | grep -i cf-cache-status
```

6. **Redeploy test (#102):** change a visible word, rebuild, upload, purge, reload
   `https://app.DOMAIN` → the change shows.

## Screenshot
1. Terminal with checks 1 to 3.
2. Cloudflare **Configuration Rules** list showing `app flexible ssl`, and **SSL/TLS
   Overview** showing Full (strict).
3. Cache Rules list.
Crop out the Cloudflare account email, account ID and zone ID (the zone ID is in the right
column of the Overview page).

## Secrets check
- The bucket policy contains no account ID (the bucket ARN never does).
- `CLOUDFLARE_API_TOKEN` lives only in your shell or a password manager.
- `.env.production.local` holds only public `VITE_` values and is git-ignored anyway.
