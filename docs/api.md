# API reference (v1 contract)

This contract is the single source of truth for the frontend mock adapter and the
backend Lambdas. Change it here first, then change both sides.

- **Base URL:** `https://api.DOMAIN` (local: the mock adapter, or `make run-api`)
- **Style:** RESTful JSON over HTTPS. No GraphQL.
- **Auth:** every route requires `Authorization: Bearer <Cognito access token>`.
  API Gateway's JWT authorizer rejects missing or invalid tokens with `401` before
  any Lambda runs. Lambdas read the user from `requestContext.authorizer.jwt.claims.sub`.
- **Origin check:** Cloudflare adds `X-Origin-Verify: <secret>`. A request without
  the right value gets `403 forbidden` (the API can't be reached by skipping Cloudflare).
- **IDs:** UUID strings. **Times:** ISO 8601 UTC strings.
- **Request ID:** every response carries `X-Request-Id`, and every error body includes it.

## Lambdas

| Lambda | Network | Routes |
|---|---|---|
| `api` | In the VPC (talks to RDS) | `/items*`, `POST /uploads`, `GET /outfits`, `PATCH /outfits/{id}`, `POST /events` |
| `ai` | Outside the VPC (talks to OpenAI, Open-Meteo, store sites) | `POST /imports`, `POST /uploads/{upload_id}/tags`, `POST /outfits`, `GET /weather` |

`ai` never connects to the database. It invokes `api` with an internal event (see the end of this file).

## Errors

All errors use one shape:

```json
{
  "error": {
    "code": "validation_failed",
    "message": "Some fields are invalid.",
    "request_id": "3f6c…",
    "fields": { "warmth": "Must be an integer from 1 to 5." }
  }
}
```

`fields` appears only on `validation_failed`.

| HTTP | `code` | When |
|---|---|---|
| 400 | `validation_failed` | Bad body or query; see `fields` |
| 400 | `bad_json` | Body is not valid JSON |
| 400 | `turnstile_failed` | Missing, invalid or expired Turnstile token |
| 400 | `unsafe_url` | Import URL is not https, or resolves to a private/metadata address |
| 401 | `unauthorized` | No or bad token (from API Gateway) |
| 403 | `forbidden` | Origin header missing or wrong |
| 404 | `not_found` | Unknown route, or the resource doesn't exist **or belongs to another user** |
| 422 | `import_blocked` | Store refused the request (403, bot wall). Message suggests photo upload |
| 422 | `not_a_product` | Page has no product data |
| 429 | `rate_limited` | Throttled (API Gateway or Cloudflare) |
| 502 | `upstream_failed` | Store page, weather or OpenAI failed or timed out |
| 503 | `ai_disabled` | AI kill switch is on (endpoints with a fallback still answer) |
| 500 | `internal` | Anything else |

## Shared shapes

### Item

```json
{
  "id": "uuid",
  "name": "Grey crewneck sweater",
  "category": "top",
  "colors": ["#8a8d91"],
  "warmth": 4,
  "formality": 2,
  "brand": "Uniqlo",
  "source_url": "https://…",
  "image_key": "uploads/<sub>/<upload_id>.jpg",
  "image_url": "https://<presigned GET, ~1 h>",
  "availability": "available",
  "tag_source": "link",
  "created_at": "2026-12-04T18:00:00Z",
  "updated_at": "2026-12-04T18:00:00Z"
}
```

| Field | Type | Rules |
|---|---|---|
| `name` | string | Required, 1 to 80 chars, trimmed |
| `category` | enum | `top`, `bottom`, `dress`, `outerwear`, `shoes`, `accessory` |
| `colors` | string[] | 1 to 5 entries, each `#rrggbb` lowercase |
| `warmth` | int | 1 (very light) to 5 (very warm) |
| `formality` | int | 1 (very casual) to 5 (formal) |
| `brand` | string \| null | Up to 60 chars |
| `source_url` | string \| null | `https://` URL, up to 2048 chars |
| `image_key` | string \| null | Must start with `uploads/<your sub>/` |
| `image_url` | string \| null | Read-only, presigned GET |
| `availability` | enum | `available`, `laundry`, `unavailable`. Default `available` |
| `tag_source` | enum | `manual`, `link`, `photo`. Default `manual` |

### Draft

A draft is an unsaved item returned by `POST /imports` and `POST /uploads/{id}/tags`.
**Nothing is stored in the database.** The user reviews it and saves it with `POST /items`.

```json
{
  "name": "Slim fit jeans",
  "category": "bottom",
  "colors": ["#2b3a55"],
  "warmth": 3,
  "formality": 2,
  "brand": "Levi's",
  "source_url": "https://…",
  "image_key": "uploads/<sub>/<upload_id>.jpg",
  "image_url": "https://<presigned GET>",
  "tag_source": "link"
}
```

### Weather

```json
{
  "location": "San Francisco",
  "temp_c": 12.4,
  "feels_like_c": 10.1,
  "precip_probability": 60,
  "wind_kph": 18.0,
  "summary": "12°C (feels 10°C), rain likely, breezy"
}
```

### Outfit

```json
{
  "id": "uuid",
  "request_id": "uuid",
  "position": 1,
  "item_ids": ["uuid", "uuid", "uuid"],
  "items": [ { "...": "Item" } ],
  "reason": "Warm knit and dark jeans for a rainy 12°C day.",
  "saved": false,
  "created_at": "…"
}
```

The outfit `id` is the **impression ID** that feedback events refer to.

## Routes

### `GET /items` (api)
Query (all optional): `category`, `availability`.
`200 { "items": [Item] }`, newest first.

### `POST /items` (api)
Body: Item fields except `id`, `image_url`, timestamps. `name`, `category`, `colors`,
`warmth` and `formality` are required. Returns `201 Item`.
An `image_key` outside `uploads/<your sub>/` returns `400 validation_failed`.
On a user's first request, a `users` row is created from the token (`sub`, `email`).

### `GET /items/{id}` (api)
`200 Item`, or `404` if it's missing or not yours.

### `PATCH /items/{id}` (api)
Body: any subset of the writable fields. `200 Item`, `404` or `400`.

### `DELETE /items/{id}` (api)
Deletes the row and its S3 photo. `204`, or `404`.

### `POST /uploads` (api)
Body: `{ "content_type": "image/jpeg" }` (`image/jpeg`, `image/png` or `image/webp`).

```json
{
  "upload_id": "uuid",
  "key": "uploads/<sub>/<upload_id>.jpg",
  "url": "https://<bucket>.s3.<region>.amazonaws.com/",
  "fields": { "key": "…", "Content-Type": "image/jpeg", "policy": "…", "x-amz-signature": "…" },
  "max_bytes": 5242880,
  "expires_in": 300
}
```

The browser sends `multipart/form-data` straight to `url` with every field in
`fields`, then `file`. S3 enforces the content type and the size cap.

### `POST /uploads/{upload_id}/tags` (ai)
Tags an uploaded photo with the vision model. The key is built from the caller's `sub`,
so another user's upload can't be named. Body: `{}`.
`200 Draft` (`tag_source: "photo"`), `404` if there's no such upload, `502`/`503` on AI failure.

### `POST /imports` (ai)
Body: `{ "url": "https://store.example/product/123", "turnstile_token": "…" }`

1. Verifies Turnstile on the server.
2. Fetches the page safely: https only, private and metadata IPs blocked on every
   redirect, plus caps on size, time and redirects.
3. Parses schema.org `Product` JSON-LD, falling back to Open Graph tags.
4. Copies the product image into `uploads/<sub>/<new id>.jpg`.
5. Asks the LLM for tags from the title and image.

`200 Draft` (`tag_source: "link"`). Errors: `turnstile_failed`, `unsafe_url`,
`import_blocked`, `not_a_product`, `upstream_failed`.

### `GET /weather` (ai)
Query: `lat` and `lon`, **or** `city`. `200 Weather`. `404` if the city isn't found,
`502` if Open-Meteo fails.

### `POST /outfits` (ai)
Body:

```json
{
  "lat": 37.77, "lon": -122.42,
  "city": null,
  "occasion": "dinner",
  "note": "a bit dressy",
  "turnstile_token": "…"
}
```

Give `lat` and `lon` **or** `city`. `occasion` is optional (up to 40 chars) and `note`
is optional (up to 200 chars).

```json
{
  "request_id": "uuid",
  "weather": { "...": "Weather" },
  "fallback_used": false,
  "outfits": [ { "...": "Outfit" } ]
}
```

- Returns 1 to 3 outfits, built only from the caller's `available` items.
- Each outfit is valid: top + bottom + shoes, or dress + shoes, with optional outerwear and accessory.
- If the LLM fails, is off, or returns nothing valid, a warmth-based fallback is used and
  `fallback_used` is `true`.
- `outfits` is empty only when the closet can't form any valid outfit; the message tells the user what's missing.
- Saves one `outfit_requests` row and the `outfits` rows.

### `GET /outfits` (api)
Query: `saved=true` (optional). `200 { "outfits": [Outfit] }`, newest first, with items expanded.

### `PATCH /outfits/{id}` (api)
Body: `{ "saved": true }`. `200 Outfit`, or `404` if not yours.

### `POST /events` (api)
Body:

```json
{
  "client_event_id": "uuid generated by the browser",
  "type": "save",
  "outfit_id": "uuid",
  "reason": null
}
```

`type`: `save`, `unsave`, `reject` or `wore`. `reason` is optional (reject only, up to 200 chars).
`201 { "id": …, "duplicate": false }` the first time, and `200 { …, "duplicate": true }`
when the same `client_event_id` is sent again. `404` if the outfit isn't yours.
`save` and `unsave` also set `outfits.saved`.

## Internal invoke contract (`ai` → `api`)

`ai` calls `lambda:InvokeFunction` on `api` with this payload:

```json
{ "internal": true, "action": "list_available_items", "payload": { "user_sub": "…" }, "request_id": "…" }
```

The `api` dispatcher accepts an internal event **only if it has no `requestContext`**,
so an HTTP request can never reach this path, even with `"internal": true` in its body.

| Action | Payload | Returns |
|---|---|---|
| `ping` | `{}` | `{ "db_version": "PostgreSQL 16.x", "extensions": ["plpgsql", "vector"] }` (from `pg_extension`, sorted) |
| `migrate` | `{}` | `{ "applied": ["001_core.sql"] }` |
| `list_available_items` | `{ "user_sub" }` | `{ "items": [Item] }` (max 150, with `image_url`) |
| `ensure_user` | `{ "user_sub", "email" }` | `{ "ok": true }` |
| `save_outfit_request` | `{ "user_sub", "request": {weather, occasion, note, model, prompt_version, latency_ms, cost_usd, fallback_used}, "outfits": [{position, item_ids, reason}] }` | `{ "request_id", "outfits": [Outfit] }`. `outfits` may be `[]` (the request row is still saved); `model` and `prompt_version` may be null. Every item must be the user's and `available`, else `validation_failed` and nothing is saved |

Replies are `{ "ok": true, "data": … }` or `{ "ok": false, "error": { "code", "message" } }`.
The **Returns** column is the `data` value.
Unknown actions return `{ "ok": false, "error": { "code": "unknown_action" } }`.
