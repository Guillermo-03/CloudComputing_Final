# 08: Private photo bucket with CORS and lifecycle (#120)

**Time:** about 15 minutes. **Region:** `us-east-1`. **Bills:** pennies of storage.

## Why
Clothing photos are personal data, so the bucket is **fully private**: Block Public Access
on, no bucket policy granting reads. Access happens only through **presigned URLs** that the
`api` Lambda signs with LabRole's credentials:
- **Upload:** `POST /uploads` returns a presigned **POST** (URL plus form fields). The browser
  sends the file **straight to S3**, so photos never pass through API Gateway (10 MB payload
  cap, 30 s timeout) or Lambda. The signed policy pins the key to `uploads/<sub>/…`, the
  content type, and a 5 MB size cap.
- **Display:** items carry a presigned **GET** URL that expires after about an hour.

Because the browser talks to S3 directly from `https://app.DOMAIN`, S3 needs a **CORS**
rule, or the browser blocks the upload response.

## Before you start
- `cloud/policies/photo-bucket-cors.json` is in the repo.
- Guide 02 created the S3 gateway endpoint (so the in-VPC `api` can delete photos).

## Steps

### A. Create the bucket
1. Console → **S3** → **Create bucket** → General purpose.
2. **Name:** `ai-closet-photos-<random>` (lowercase letters and digits, e.g. 6 random
   characters; bucket names are global). *Why random:* avoids collisions and doesn't
   reveal anything about you.
3. **Object Ownership:** ACLs disabled.
4. **Block Public Access:** **all four boxes on**. *Why:* even a mistaken policy or ACL
   can't make a photo public.
5. **Versioning:** off (a deleted item's photo should really go away).
6. **Default encryption:** **SSE-S3** (Amazon S3 managed keys). Bucket key: default.
   *Why SSE-S3, not KMS:* encryption at rest at no cost and no key policy for LabRole to
   trip over.
7. **Tags:** `project=ai-closet` → **Create bucket**.

### B. CORS
1. Bucket → **Permissions** → **Cross-origin resource sharing (CORS)** → **Edit**.
2. Paste `cloud/policies/photo-bucket-cors.json` with `DOMAIN` replaced → **Save changes**.

What each part does:
| Field | Value | Why |
|---|---|---|
| `AllowedOrigins` | `https://app.DOMAIN`, `http://localhost:5173` | Only our app (and local dev) may read S3's responses in the browser |
| `AllowedMethods` | `POST`, `GET`, `PUT` | POST for the presigned upload form, GET for images fetched by script, PUT in case the upload switches to a presigned PUT |
| `AllowedHeaders` | `*` | The browser may send `content-type` and others on preflight |
| `ExposeHeaders` | `ETag` | Lets the app read the uploaded object's ETag |
| `MaxAgeSeconds` | 3000 | Browser caches the preflight for 50 minutes |

CORS is **not** access control: it only tells browsers which sites may read responses. The
presigned signature is what authorizes the request.

### C. Optional: refuse plain HTTP
Bucket → **Permissions** → **Bucket policy** → **Edit** → paste, with `<bucket>` replaced:

```json
{
  "Version": "2012-10-17",
  "Statement": [{
    "Sid": "DenyInsecureTransport",
    "Effect": "Deny",
    "Principal": "*",
    "Action": "s3:*",
    "Resource": ["arn:aws:s3:::<bucket>", "arn:aws:s3:::<bucket>/*"],
    "Condition": { "Bool": { "aws:SecureTransport": "false" } }
  }]
}
```

*Why:* encryption in transit is enforced by the bucket, not just by habit. It's a Deny, so
it doesn't conflict with Block Public Access.

### D. Lifecycle rule
1. Bucket → **Management** → **Create lifecycle rule**.
2. **Name:** `abort-incomplete-multipart`. **Scope:** apply to all objects (acknowledge).
3. **Lifecycle rule actions:** tick only **Delete expired object delete markers or
   incomplete multipart uploads** → **Delete incomplete multipart uploads** → **Number of
   days: 1**.
4. **Create rule**.

*Why only this:* objects under `uploads/` are both drafts **and** the photos of saved items
(an item's `image_key` points at the same object), so we can't expire that prefix. Failed
multipart uploads leave invisible, billed parts; this rule cleans them up.

**Known limitation:** if a user uploads a photo and never saves the draft, the photo stays
(an orphan). Fixes for later: upload drafts under a `drafts/` prefix with a 1-day expiry and
copy to `uploads/` on save, or a scheduled cleanup that deletes keys no item references.

## Record (non-secret)
- Bucket name `ai-closet-photos-<random>` (→ `PHOTO_BUCKET` on both Lambdas)
- Block Public Access: all on; encryption SSE-S3; TLS-only policy: yes/no
- CORS origins and methods
- Lifecycle: abort incomplete multipart uploads after 1 day; orphan drafts are a known
  limitation

## Verify
Upload any test image to `uploads/test/cat.jpg` in the Console first.

```sh
B=ai-closet-photos-<random>

# 1. Unsigned object URL is refused: expect 403
curl -sI https://$B.s3.amazonaws.com/uploads/test/cat.jpg | head -1

# 2. CORS preflight from the app origin succeeds: expect 200 and
#    Access-Control-Allow-Origin: https://app.DOMAIN
curl -si -X OPTIONS https://$B.s3.amazonaws.com/ \
  -H 'Origin: https://app.DOMAIN' -H 'Access-Control-Request-Method: POST' \
  | grep -iE '^HTTP|^access-control'

# 3. A foreign origin is refused: expect 403 and no Access-Control-Allow-Origin
curl -si -X OPTIONS https://$B.s3.amazonaws.com/ \
  -H 'Origin: https://evil.example' -H 'Access-Control-Request-Method: POST' | head -1

# 4. Settings, read-only
aws s3api get-public-access-block --bucket $B
aws s3api get-bucket-encryption --bucket $B --query 'ServerSideEncryptionConfiguration.Rules[0].ApplyServerSideEncryptionByDefault'
aws s3api get-bucket-lifecycle-configuration --bucket $B
```

5. A presigned GET works (proves access is by signature): Console → the object →
   **Object actions → Share with a presigned URL** → 5 minutes → open it in a browser.

Delete `uploads/test/cat.jpg` afterwards.

## Screenshot
1. Terminal with checks 1 and 2.
2. **Permissions** tab showing Block Public Access *On* and the CORS JSON.
Crop out the account ID. Don't screenshot a presigned URL (it's a working credential until
it expires).

## Secrets check
- The CORS file contains only origins.
- Presigned URLs are temporary credentials: don't paste them into the repo or chat.
