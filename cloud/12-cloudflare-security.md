# 12: Cloudflare WAF, rate limiting and DDoS protection (#103)

**Time:** about 25 minutes. **Bills:** no (Free plan).

## Why
The course requires **Layer 3/4 and Layer 7** protection at the perimeter. Because `app` and
`api` are **proxied** records, every request lands on Cloudflare first, and only clean
traffic reaches AWS.

| Layer | Threat | Cloudflare feature | Our setting |
|---|---|---|---|
| L3/L4 (network/transport) | SYN floods, UDP/ICMP floods, reflection attacks | **Network-layer DDoS protection**: always on, unmetered, for all proxied traffic. Attack traffic is absorbed across Cloudflare's network and never reaches AWS, because AWS only ever sees connections from Cloudflare | Nothing to switch on; we confirm it |
| L7 (HTTP) floods | Huge numbers of HTTP requests | **HTTP DDoS attack protection** managed ruleset, on by default | Default sensitivity |
| L7 exploits | SQL injection, XSS, known CVE probes | **Cloudflare Free Managed Ruleset** (WAF) | On |
| L7 abuse | One IP hammering the API | **Rate limiting rule** (Free plan: one rule) | 60 requests / 10 s per IP on `api.DOMAIN` → block 10 s |
| Bots | Scripted abuse of costly endpoints | **Turnstile** (guide 05) on Import and Generate; Bot Fight Mode | Bot Fight Mode **off** (see below) |

Layered with **API Gateway throttling** (rate 20, burst 40; guide 10) behind it: Cloudflare
stops a single abusive IP, API Gateway caps the total.

## Before you start
- Guide 04 done (proxied `app`). Guide 11 is needed only for the 429 test at the end; you
  can create the rules before `api` exists.

## Steps
Cloudflare moved WAF settings into **Security → Security rules** (and **Security →
Settings**) in 2025. If the paths below don't match, look there; the labels may differ
slightly.

### A. Confirm DDoS protection
1. Zone → **Security → DDoS** (or **Security → Settings → DDoS protection**).
2. Confirm **HTTP DDoS attack protection** shows as **enabled/deployed**, default action and
   sensitivity. Don't change them.
3. Network-layer (L3/4) DDoS has no switch on Free; it's on for every proxied record. In the
   write-up, say so and cite Cloudflare's DDoS docs.

### B. Managed WAF rules
1. Zone → **Security → WAF → Managed rules** (or **Security → Security rules → Managed
   rules**).
2. Find **Cloudflare Free Managed Ruleset**. If it shows **Deploy** or is disabled, deploy
   it; if it's already **Enabled**, leave it.
   *Why:* blocks common high-impact exploits (for example, well-known vulnerability probes)
   before they reach S3 or API Gateway.

### C. Rate limiting rule
1. Zone → **Security → WAF → Rate limiting rules** (or **Security rules → Create rule →
   Rate limiting rule**) → **Create rule**.
2. **Rule name:** `api per-ip limit`.
3. **If incoming requests match:** **Hostname** **equals** `api.DOMAIN`. (Expression:
   `(http.host eq "api.DOMAIN")`.)
4. **With the same characteristics:** **IP** (the only option on Free).
5. **When rate exceeds:** **60** requests per **10 seconds**.
6. **Then take action:** **Block**, **for 10 seconds** (Free plan's duration). Response:
   default (status **429**).
7. **Deploy**.

*Why 60 / 10 s:* a busy user (loading the closet, images are on S3 not the API, saving
items) makes a handful of API calls per second at most. 6 per second sustained from one IP
is clearly a script. The Free plan allows a single rule with a 10-second window, so we spend
it on the API, where requests cost money; the static app is cached at the edge.

### D. Bot Fight Mode decision
1. Zone → **Security → Bots** (or **Security → Settings**).
2. Leave **Bot Fight Mode off** and record why:
   - On Free it applies to the **whole zone**; it can't be scoped to `app` only.
   - It challenges requests that look automated, and a JavaScript challenge can't be solved
     by a `fetch()` call to `api.DOMAIN`, so legitimate API calls (and our `curl` tests) could
     fail. Cloudflare's docs also note it can't be skipped with WAF custom rules.
   - Turnstile already protects the two expensive endpoints, and the rate limit covers
     floods.
   If you want to show it working, turn it on briefly, test the app, then decide; record
   the outcome either way.

### E. Optional: Security Events as evidence
Zone → **Security → Events** (or **Analytics → Security**): after the 429 test you'll see
the rate-limit rule's blocks. Good screenshot material.

## Record (non-secret)
- HTTP DDoS ruleset: enabled (default sensitivity); L3/4: always on
- Free Managed Ruleset: enabled
- Rate limit: `api per-ip limit`, `http.host eq "api.DOMAIN"`, 60 requests / 10 s per IP,
  block 10 s, response 429
- Bot Fight Mode: off, with the reason above
- Date of the 429 test and its counts

## Verify
After guide 11 (`api.DOMAIN` live). 100 requests, 20 in parallel; no token needed, since
Cloudflare counts requests before API Gateway's 401:

```sh
seq 1 100 | xargs -P 20 -I{} curl -s -o /dev/null -w '%{http_code}\n' https://api.DOMAIN/items \
  | sort | uniq -c
# expect a mix like:  60 401   40 429
```

Cloudflare counts per data center and slightly approximately, so the split won't be exactly
60/40. What matters is that `429`s appear. If none do, run it again immediately (the window
is only 10 s).

Then within 10 seconds, `curl -si https://api.DOMAIN/items | head -1` still shows `429`;
after 10 seconds it's back to `401`.

WAF smoke test (the managed rules may or may not match this exact probe; a `403` with a
Cloudflare block page means a rule fired, a `401` means it passed through to the authorizer):

```sh
curl -si "https://api.DOMAIN/items?q=%3Cscript%3Ealert(1)%3C/script%3E" | head -1
```

## Screenshot
1. Terminal with the `uniq -c` counts showing `429`.
2. **Rate limiting rules** list showing the rule and threshold.
3. **Managed rules** showing the Free Managed Ruleset enabled.
4. **Security Events** with the rate-limit blocks (blur or crop client IPs; yours is in
   there).
Crop out the Cloudflare account email, account ID and zone ID.

## Secrets check
Nothing secret here. Your own public IP appears in Security Events: crop it before
committing screenshots.
