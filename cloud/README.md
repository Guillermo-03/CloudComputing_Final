# Cloud guides

One AWS or Cloudflare Console guide per tier. Every resource is created **by hand** in
the Console: no Amplify, no PaaS, no infrastructure-as-code generators.

Each guide lists:
- the steps to click, with exact values
- why each setting matters
- the non-secret values to record
- a command that checks it worked

Use placeholders like `DOMAIN`, `<account-id>` and `<bucket>`. **Never** commit account
IDs, keys, passwords or screenshots that show them; this repo is public.

`policies/` holds IAM, bucket and CORS JSON with placeholders.
