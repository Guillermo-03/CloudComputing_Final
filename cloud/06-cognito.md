# 06: Cognito user pool with managed login (#110)

**Time:** about 40 minutes. **Region:** `us-east-1`. **Bills:** no at our volume (the
Essentials plan has a free tier of monthly active users; check the pricing page if unsure).

## Why
The course requires managed identity, and building login ourselves is how apps get hacked.
**Cognito** stores users and passwords (hashed, with lockout), sends verification emails,
and issues signed **JWTs**. Its **managed login** pages handle sign-up, sign-in and
"forgot password", so our SPA never touches a password.

The SPA uses the **authorization code grant with PKCE**:
1. The SPA makes a random `code_verifier`, hashes it into a `code_challenge`, and redirects
   to Cognito with the challenge.
2. After sign-in, Cognito redirects back to `https://app.DOMAIN/?code=…&state=…`.
3. The SPA swaps the code plus the original verifier for tokens.

A stolen `code` is useless without the verifier, which never left the browser tab. That's
why a **public client with no secret** is safe: a secret in a SPA would be public anyway.
(Cognito doesn't have a "require PKCE" switch for this; the protection comes from the SPA
always sending the challenge, which our hand-written flow does.)

API Gateway later checks the **access token**'s signature, issuer and `client_id` (guide 10),
and the Lambdas read the user's `sub` from it to filter every query.

## Before you start
- Spike check 1 passed (managed login domain works in the lab).
- You know `DOMAIN`. Cognito accepts `http://` only for `localhost`; everything else must be
  `https://`.

## Steps
The Cognito console was redesigned in late 2024 and keeps changing. Labels below may differ
slightly; the settings are what matter.

### A. Create the pool and app client
1. Console → **Cognito** → **User pools** → **Create user pool**.
2. **Application type:** **Single-page application (SPA)**. *Why:* this preset creates a
   **public** client with **no client secret**.
3. **Name your application:** `ai-closet-spa`.
4. **Options for sign-in identifiers:** **Email** only.
5. **Self-registration:** **Enable**. **Required attributes for sign-up:** `email` (already
   required by email sign-in). You may add `name`.
6. **Return URL:** `https://app.DOMAIN/` (exact, with the trailing slash).
7. **Create user directory** (or *Create*). The wizard creates the pool, the app client and
   usually a Cognito domain with a random prefix.
8. If the pool got an auto-generated name, that's fine. Add tags: pool → **Settings** (or
   **Overview**) → **Tags** → `project=ai-closet` and `Name=ai-closet-users`. If a rename
   option exists, rename it to `ai-closet-users`.

### B. Sign-up, verification and password policy
1. Pool → **Authentication → Sign-up**:
   - **Self-registration:** enabled.
   - **Cognito-assisted verification:** on, **send email message, verify email address**.
     *Why:* proves the user owns the address before the account is confirmed.
2. Pool → **Authentication → Authentication methods**:
   - **Email:** the default "Send email with Cognito" is fine. Limit: about 50 emails a day,
     enough for the demo.
   - **Password policy → Edit → Custom:** minimum length **12**, require **lowercase,
     uppercase, numbers**, symbols optional, temporary password expiry 7 days. *Why:*
     length beats complexity, and 12 plus mixed case resists guessing. Record the policy.
3. Pool → **Authentication → Sign-in**:
   - **MFA:** optional or off (record which). *Why off is acceptable:* demo simplicity;
     production would require it.
   - **Account recovery:** email only.
   - **User account lockout** is automatic.
4. Pool → **Settings** (or **Advanced**): if **Deletion protection** is on, leave it until
   teardown (guide 13 turns it off).

### C. Domain
1. Pool → **Branding → Domain**.
2. If a domain already exists with a random prefix, you may keep it. To pick your own,
   delete it (**Actions → Delete Cognito domain**), then **Actions → Create Cognito domain**
   → prefix `ai-closet-<random>` (lowercase, must be globally unique).
3. **Branding version:** **Managed login** (not *Hosted UI (classic)*). *Why:* the newer
   pages have the branding editor and are what the course demo shows.
4. Record the full domain: `ai-closet-<random>.auth.us-east-1.amazoncognito.com`.

*Why a Cognito-prefix domain, not `auth.DOMAIN`:* a custom auth domain needs its own ACM
cert and DNS, extra work with no grading value.

### D. App client settings
Pool → **Applications → App clients** → `ai-closet-spa`.
1. **App client information** card: confirm **Client secret: none** (shows `-` or no secret
   field). If there's a secret, you picked the wrong application type; create a new client of
   type SPA.
2. **Edit** the app client information:
   - **Authentication flows:** keep **ALLOW_REFRESH_TOKEN_AUTH** and **ALLOW_USER_SRP_AUTH**;
     leave **ALLOW_USER_PASSWORD_AUTH** off. *Why:* managed login does the sign-in; we never
     send raw passwords to Cognito's API.
   - **Token expiration** (record these):
     | Token | Value | Why |
     |---|---|---|
     | Authentication flow session | 3 minutes (default) | Time to finish the login page |
     | ID token | 60 minutes (default) | |
     | Access token | 60 minutes (default) | Short window if one leaks; API Gateway rejects it after this |
     | Refresh token | **1 day** (default is 30 days) | Shorter is safer for tokens kept in a browser; long enough for the demo |
   - **Enable token revocation:** on. **Prevent user existence errors:** on (hides whether an
     email is registered).
   - Save.
3. **Login pages** tab → **Managed login pages configuration** → **Edit**:
   - **Allowed callback URLs:** `https://app.DOMAIN/` and `http://localhost:5173/`.
   - **Allowed sign-out URLs:** `https://app.DOMAIN/` and `http://localhost:5173/`.
     *Why the site root:* Cognito forbids `#` in callback URLs, and our app uses hash
     routing, so we come back to `/` and the SPA reads `?code=&state=` on load. The URL must
     match **exactly**, trailing slash included.
   - **Identity providers:** **Cognito user pool** (Google is added in guide 07).
   - **OAuth 2.0 grant types:** **Authorization code grant** only. Not *Implicit* (it puts
     tokens in the URL).
   - **OpenID Connect scopes:** `openid`, `email`, `profile`. Untick `phone` and
     `aws.cognito.signin.user.admin`. *Why:* least privilege; the app only needs identity.
   - Save.

### E. Style managed login
1. Pool → **Branding → Managed login** → **Create a style** (or **Create**) → app client
   `ai-closet-spa`.
2. In the branding editor, match the app: primary button colour and background from the
   app's palette, the app logo (PNG/SVG, no personal info), light or dark mode as the app.
   Optional: favicon, font.
3. **Save changes**. Changes can take a minute to show.

### F. Sign up a test user
1. App client → **View login page** (or open the authorize URL in Verify step 2).
2. **Create an account** with an email you own and a password that meets the policy.
3. Enter the emailed code. You land on `https://app.DOMAIN/?code=…`. Before the real app
   is deployed, the placeholder page loads; the `code` in the address bar is what matters.
4. Pool → **Users**: the user shows **Confirmed**, email verified **Yes**.

## Record (non-secret)
These are public identifiers: they appear in the browser anyway.
- User pool ID: `us-east-1_XXXXXXXXX` (goes into the API Gateway issuer URL)
- App client ID (→ `VITE_COGNITO_CLIENT_ID`, and the JWT authorizer audience)
- Domain: `ai-closet-<random>.auth.us-east-1.amazoncognito.com` (→ `VITE_COGNITO_DOMAIN`;
  give it as `https://…` unless the frontend README says host only)
- Redirect and logout URIs: `https://app.DOMAIN/` (prod) and `http://localhost:5173/`
  (local) (→ `VITE_COGNITO_REDIRECT_URI`, `VITE_COGNITO_LOGOUT_URI`)
- Password policy, MFA choice, token lifetimes

## Verify
1. **The client has no secret:**
   ```sh
   aws cognito-idp describe-user-pool-client --region us-east-1 \
     --user-pool-id <user-pool-id> --client-id <client-id> \
     --query 'UserPoolClient.{secret:ClientSecret,flows:AllowedOAuthFlows,scopes:AllowedOAuthScopes,callbacks:CallbackURLs}'
   # expect secret: null, flows: ["code"], scopes: openid email profile
   ```
2. **Sign-in redirects back with a code, and PKCE works without a secret.** This is also how
   you get an access token for testing guides 10 to 12. Run in one terminal session:
   ```sh
   COGNITO_DOMAIN=ai-closet-<random>.auth.us-east-1.amazoncognito.com
   CLIENT_ID=<client-id>
   REDIRECT=http://localhost:5173/
   VERIFIER=$(openssl rand -base64 48 | tr -d '=+/\n' | cut -c1-64)
   CHALLENGE=$(printf %s "$VERIFIER" | openssl dgst -sha256 -binary | openssl base64 | tr '+/' '-_' | tr -d '=\n')
   open "https://$COGNITO_DOMAIN/oauth2/authorize?response_type=code&client_id=$CLIENT_ID&redirect_uri=$REDIRECT&scope=openid+email+profile&state=test&code_challenge_method=S256&code_challenge=$CHALLENGE"
   # Sign in. The browser goes to http://localhost:5173/?code=XXXX&state=test
   # (the page may fail to load if nothing runs locally; that's fine). Copy the code:
   CODE=<paste-code>
   TOKENS=$(curl -s -X POST "https://$COGNITO_DOMAIN/oauth2/token" \
     -H 'Content-Type: application/x-www-form-urlencoded' \
     -d grant_type=authorization_code -d client_id=$CLIENT_ID -d code=$CODE \
     -d redirect_uri=$REDIRECT -d code_verifier=$VERIFIER)
   echo "$TOKENS" | python3 -c 'import json,sys; print(list(json.load(sys.stdin)))'
   # expect ['id_token', 'access_token', 'refresh_token', 'expires_in', 'token_type']
   ACCESS_TOKEN=$(echo "$TOKENS" | python3 -c 'import json,sys; print(json.load(sys.stdin)["access_token"])')
   ```
   The code is single-use and expires in minutes; repeat from `open` if it fails. Tokens are
   short-lived credentials kept only in this shell's variables: don't paste them anywhere.
   `$ACCESS_TOKEN` is valid for 60 minutes; guides 10 to 12 use it.
3. Wrong verifier fails: rerun the `curl` with `-d code_verifier=wrong` on a fresh code →
   `invalid_grant`. That's PKCE doing its job.

## Screenshot
1. The managed login page with your branding (no email typed in).
2. App client → **Login pages** showing callback/sign-out URLs, grant type and scopes.
3. **Users** list with the test user Confirmed. Crop or blur the email.
Crop out the account ID. The pool ID and client ID may stay visible.

## Secrets check
- There is no client secret, by design.
- Never paste tokens or the test user's password. The pool ID, client ID and domain are
  public config.
