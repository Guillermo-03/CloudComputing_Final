# 05: Turnstile widget (#104)

**Time:** about 10 minutes. **Bills:** no (free).

## Why
Two requests are expensive: **Import from link** (fetches a store page and calls the LLM)
and **Generate outfits** (calls the LLM). A bot hammering them would burn OpenAI credit.
**Turnstile** is Cloudflare's CAPTCHA replacement: the browser widget produces a one-time
token, and the `ai` Lambda checks that token with Cloudflare's `siteverify` API **on the
server** before doing any work. A browser-only check would be useless, because a script can
skip the browser.

Turnstile has two keys:
- **Site key**: public, embedded in the page. It goes in `VITE_TURNSTILE_SITE_KEY`.
- **Secret key**: proves to Cloudflare that the verify call comes from us. It goes **only**
  in the `ai` Lambda's `TURNSTILE_SECRET_KEY` environment variable (guide 09). Never in git,
  never in the frontend, never in chat.

## Before you start
- Guide 01: the zone is Active (Turnstile itself doesn't strictly need it, but the hostname
  should be one you control).

## Steps
1. dash.cloudflare.com → left menu **Turnstile** (account level, not inside the zone; the
   location may differ slightly) → **Add widget** (or *Add site*).
2. **Widget name:** `ai-closet`.
3. **Hostnames:** add `app.DOMAIN` and `localhost`.
   *Why both:* the widget only issues tokens on listed hostnames, so production and local
   dev both work, and a copy of our site key on someone else's site doesn't.
   - If the dashboard refuses `localhost`, skip it and use Cloudflare's documented **test
     site key** `1x00000000000000000000AA` in your local `.env.local` (it always passes;
     the matching test secret is `1x0000000000000000000000000000000AA`). These test keys are
     public and safe to write down; never put them in the production Lambda.
4. **Widget mode:** **Managed**. *Why:* Cloudflare decides per visitor whether to show a
   checkbox; most real users see nothing to click.
5. **Pre-clearance:** No. → **Create**.
6. The next page shows the **Site key** and **Secret key**.
   - Copy the **site key** into your notes (public).
   - Copy the **secret key** straight into a password manager, or leave it in the
     dashboard and copy it when you reach guide 09. Don't put it in a file in the repo.

## Record (non-secret)
- Widget name `ai-closet`, mode Managed, hostnames `app.DOMAIN`, `localhost`
- Site key (public; it goes into `frontend/.env.local` and `.env.production.local` as
  `VITE_TURNSTILE_SITE_KEY`, both git-ignored, and you can paste it to Claude)
- Where the secret lives: "Turnstile dashboard / password manager → `ai` Lambda env
  `TURNSTILE_SECRET_KEY`"

## Verify
1. Console check: **Turnstile** list shows `ai-closet` with both hostnames.
2. No key in the repo. Real Turnstile keys start with `0x4AAAA`:
   ```sh
   git grep -n '0x4AAAA[A-Za-z0-9_-]\{10,\}' || echo "clean"
   ```
3. Server-side check works with your secret, without typing it on the command line (it
   would land in shell history). Expect `"success": false` with `invalid-input-response`,
   which proves the secret is accepted and the dummy token rejected:
   ```sh
   read -rs TS_SECRET   # paste the secret, press Enter (nothing is echoed)
   curl -s https://challenges.cloudflare.com/turnstile/v0/siteverify \
     --data-urlencode "secret=$TS_SECRET" --data-urlencode "response=dummy"; echo
   unset TS_SECRET
   ```
   A wrong secret returns `invalid-input-secret` instead.
4. End to end (after guide 09/10): Import from link or Generate outfits works in the app,
   and the same request with a missing token returns `400 turnstile_failed`.

## Screenshot
The widget's settings page showing the name, hostnames and mode, with the **secret key
hidden** (don't click reveal; crop it out if visible). The site key may be visible. Crop out
the account email and account ID.

## Secrets check
- Secret key: only in the Turnstile dashboard, a password manager and the `ai` Lambda
  env var.
- Run the `git grep` above before every commit that touches config.
