# 07: Google sign-in through Cognito (#111)

**Time:** about 30 minutes. **Bills:** no.

## Why
The course requires a **third-party OAuth/OIDC identity provider**. We add Google as a
**federated** provider *behind* Cognito: the managed login page shows **Continue with
Google**, Google authenticates the user, sends Cognito an OIDC response, and Cognito issues
its **own** tokens. The SPA and API Gateway don't change at all: they still see Cognito
tokens with a Cognito `sub`.

Two keys from Google:
- **Client ID**: public (it appears in the browser during the redirect).
- **Client secret**: lets Cognito exchange Google's code for Google's tokens. It goes **only**
  into the Cognito console. Never git, never chat.

## Before you start
- Guide 06 is done. You know the Cognito domain
  `ai-closet-<random>.auth.us-east-1.amazoncognito.com`.
- A Google account (personal is fine).

## Steps
Google renamed parts of its console in 2025 ("Google Auth Platform" with **Branding**,
**Audience**, **Data access** and **Clients** pages). Labels may differ slightly; the values
are what matter.

### A. Google Cloud project and consent screen
1. https://console.cloud.google.com → project picker → **New project** → name `ai-closet` →
   **Create** → select it.
2. Menu → **APIs & Services → OAuth consent screen** (may open **Google Auth Platform**) →
   **Get started**.
3. **App information:** app name `AI Closet`, user support email: yours.
4. **Audience:** **External**. *Why:* Internal requires a Google Workspace organization.
5. **Contact information:** your email → agree → **Create**.
6. **Branding** page: **Authorized domains** → add `amazoncognito.com`. *Why:* Google
   only redirects to domains listed here, and our redirect goes to the Cognito domain.
   Optionally add `DOMAIN` with app home page `https://app.DOMAIN/`.
7. **Data access** (scopes): add `openid`, `.../auth/userinfo.email`,
   `.../auth/userinfo.profile`. These are non-sensitive, so no Google verification is needed.
8. **Audience** page: publishing status stays **Testing** → **Test users → Add users** →
   your Google account plus anyone who must sign in for the demo (teammates, the
   instructor). *Why:* in Testing, only listed users can sign in (up to 100). If graders
   will use their own Google accounts and you can't list them, **Publish app**. With only
   non-sensitive scopes this normally doesn't need a review, but check the warning it shows.

### B. Google OAuth client
1. **Clients** (or **APIs & Services → Credentials → Create credentials → OAuth client ID**)
   → **Create client**.
2. **Application type:** **Web application**. **Name:** `ai-closet-cognito`.
3. **Authorized JavaScript origins:** `https://ai-closet-<random>.auth.us-east-1.amazoncognito.com`
4. **Authorized redirect URIs:**
   `https://ai-closet-<random>.auth.us-east-1.amazoncognito.com/oauth2/idpresponse`
   *Why exactly this:* `/oauth2/idpresponse` is the Cognito endpoint that receives Google's
   answer. Google rejects any redirect not listed here, which stops an attacker from sending
   codes to their own site.
5. **Create**. Copy the **Client ID** and **Client secret** now. Google may show the secret
   only once; keep this tab open and paste it into Cognito in the next section.

### C. Add Google to Cognito
1. AWS → **Cognito** → your pool → **Authentication → Social and external providers** →
   **Add identity provider** → **Google**.
2. **Client ID:** paste. **Client secret:** paste.
3. **Authorized scopes:** `openid email profile` (space-separated).
4. **Attribute mapping** (user pool attribute ← Google attribute):
   - `email` ← `email`
   - `name` ← `name`
   - (`username` ← `sub` is filled in for you.)
   *Why:* our pool requires `email`, and the `api` Lambda creates the `users` row from the
   token's email.
5. **Add identity provider**.
6. Pool → **Applications → App clients** → `ai-closet-spa` → **Login pages** → **Edit** →
   **Identity providers:** tick **Google** (keep **Cognito user pool**) → **Save changes**.

### D. Try it
1. Open the login page (app client → **View login page**, or the authorize URL from guide 06
   Verify step 2). It now shows **Continue with Google**.
2. Click it → pick a test-user Google account → consent → you land on
   `https://app.DOMAIN/?code=…` (or `http://localhost:5173/?code=…`).
3. Pool → **Users**: a new user with a username like `google_1234…` and status
   **External provider**.

**Known limitation:** the same email signing up once with a password and once with Google
creates **two separate users** (two `sub`s, two closets). Cognito can link them only with an
admin API call (`AdminLinkProviderForUser`) or a pre-sign-up trigger; that's out of scope.
Tell demo users to stick to one method.

## Record (non-secret)
- Google Cloud project: `ai-closet`; consent screen External, status Testing or In production
- Test users: count only (not their emails)
- Google OAuth client name `ai-closet-cognito`; redirect URI as above
- Cognito IdP: Google, scopes `openid email profile`, mapping email→email, name→name
- Google enabled on `ai-closet-spa`: yes

## Verify
```sh
# Google is listed on the client (read-only)
aws cognito-idp describe-user-pool-client --region us-east-1 \
  --user-pool-id <user-pool-id> --client-id <client-id> \
  --query 'UserPoolClient.SupportedIdentityProviders'
# expect ["COGNITO", "Google"]

# The IdP's mapping and scopes, without printing the client secret
aws cognito-idp describe-identity-provider --region us-east-1 \
  --user-pool-id <user-pool-id> --provider-name Google \
  --query 'IdentityProvider.{mapping:AttributeMapping,scopes:ProviderDetails.authorize_scopes}'

# A Google user exists: count users whose username starts with google_
aws cognito-idp list-users --region us-east-1 --user-pool-id <user-pool-id> \
  --query 'length(Users[?starts_with(Username, `google_`)])'
```

Note: `describe-identity-provider` without the `--query` prints the client secret. Always
keep the query.

## Screenshot
1. The managed login page with **Continue with Google**.
2. Cognito **Users** list showing a `google_…` user (blur the email).
3. Google client page showing the redirect URI. **Crop out the client secret** and the
   project number.
Crop out the AWS account ID.

## Secrets check
- The Google client secret exists only in Google's console and Cognito.
- Never run `describe-identity-provider` without `--query` while screen-sharing or
  recording.
