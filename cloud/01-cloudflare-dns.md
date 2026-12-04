# 01: Move the domain's DNS to Cloudflare (#100)

**Do this first.** A nameserver change can take minutes or up to 24 hours to spread, and
`app.DOMAIN`, `api.DOMAIN`, the ACM certificate and Turnstile all wait on it.

## Why
Cloudflare becomes the **authoritative DNS** for the domain. Once it answers DNS, any
record you mark **Proxied** (orange cloud) sends traffic through Cloudflare's network.
That one change gives us the CDN cache, TLS termination with HTTPS redirect, DDoS
protection and the WAF: four course requirements.

## Steps

1. Sign in at dash.cloudflare.com → **Add a domain** → enter `DOMAIN` (the apex, e.g.
   `example.com`, not `app.example.com`).
2. Choose **Free** plan. It covers DNS, CDN, Universal SSL, DDoS, managed WAF rules,
   one rate-limiting rule and Turnstile.
3. **Review DNS records.** Cloudflare scans your current DNS and imports what it finds.
   - Keep anything you already use, such as **MX records** for email.
   - Delete parking-page records the registrar added (often an `A @` or `CNAME www`
     pointing at the registrar's parking IP).
   - Don't add `app` or `api` yet; later guides do that.
4. Cloudflare shows **two nameservers**, like `xxx.ns.cloudflare.com` and
   `yyy.ns.cloudflare.com`. Copy them.
5. At your **registrar** (where you bought the domain), open the domain's DNS or
   nameserver settings → choose **Custom nameservers** → replace the existing ones with
   the two Cloudflare names → save.
   - If the registrar has **DNSSEC** on, turn it **off** first. Leaving it on while
     switching nameservers breaks resolution. You can turn it back on later through Cloudflare.
6. Back in Cloudflare, click **Check nameservers**. The zone's status changes from
   *Pending* to **Active** once the registrar change has spread. Cloudflare emails you when it does.

## Record (non-secret)
- Domain: `DOMAIN`
- Cloudflare nameservers (they're public anyway)
- Date and time the zone became Active

## Verify
```sh
dig NS DOMAIN +short          # should list the two *.ns.cloudflare.com names
dig NS DOMAIN @1.1.1.1 +short # same answer from Cloudflare's resolver
```

Screenshot: the Cloudflare **Overview** page showing **Active**. Crop out the account
email and account ID.

## Then
Tell Claude the zone is Active (and the domain name, if you're fine with it in the
docs; it will be public anyway). Next: Turnstile (#104) and the S3 site (#101/#102).
