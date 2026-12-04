# ai_core

Pure Python library used by the `ai` Lambda (`functions/ai/handler.py`). Standard library
only for HTTP (`urllib`, `http.client`, `ssl`); boto3 is used only by the handler.

| Module | What it does |
|---|---|
| `httpkit.py` | Event parsing, origin check, typed errors, JSON responses and log lines |
| `llm.py` | OpenAI Chat Completions with strict JSON schema, local re-validation, retry, kill switch, cost logs |
| `prompts/` | Versioned prompt files (`<name>.v<N>.txt`) |
| `fetch.py` | SSRF-safe fetch of store pages (`fetch_html`) and product images (`fetch_image`) |
| `parse.py` | schema.org `Product` JSON-LD, falling back to Open Graph → `ProductInfo` |
| `tags.py` | `tag_item(...)`: LLM tags for a draft (shared by link import and photo tags), plus page-only defaults |
| `weather.py` | Open-Meteo forecast and city geocoding → the `Weather` shape in `docs/api.md` |
| `turnstile.py` | Server-side Cloudflare Turnstile check (fails closed) |
| `outfits.py` | Outfit picking: one LLM call, server-side validation, warmth fallback |

## LLM client (`llm.py`)

- `complete_json(prompt=, version=, schema_name=, schema=, user_text=, image=None)` returns an
  `LLMResult` (data, model, prompt_version, tokens, cost_usd, latency_ms).
- Model from `OPENAI_MODEL` (required, no default), key from `OPENAI_API_KEY` (never logged).
- 20 s timeout and one retry on a timeout, 429 or 5xx. An optional `deadline` skips attempts
  that can't finish inside the Lambda's time budget.
- Output is parsed and then validated **again** by a small local validator (types, enums,
  ranges, patterns, required keys, no extra keys). Anything invalid raises `LLMError`, so bad
  output never reaches callers as data.
- `AI_DISABLED=true` raises `AIDisabled` (a subclass of `LLMError`) before any network call.
- One `llm_call` log line per call: model, prompt_version, prompt/completion tokens,
  `cost_usd` (from `OPENAI_PRICE_IN_PER_1M` / `OPENAI_PRICE_OUT_PER_1M`, default 0),
  latency_ms, attempts, ok/error.

## Prompt versioning

Prompts live in `prompts/<name>.v<N>.txt` and are loaded by name and version
(`load_prompt("tag_item", 1)`). Never edit a released prompt in place: copy it to `v<N+1>`,
change the version constant in the caller (`tags.VERSION`, `outfits.VERSION`), and ship.
Every result carries `prompt_version` (e.g. `pick_outfits.v1`), which is logged and saved
with each outfit request, so results can be compared across versions.

## SSRF rules (`fetch.py`)

Checked on the first URL **and on every redirect**:

1. `https` only, port 443 only, no `user:pass@` in the URL.
2. The host is resolved with `getaddrinfo`; the URL is refused if **any** address is private,
   loopback, link-local, multicast, reserved, unspecified, not globally routable, CGNAT
   (`100.64.0.0/10`), or a metadata address (`169.254.169.254`, `fd00:ec2::254`). IPv4
   embedded in IPv6 (mapped `::ffff:a.b.c.d`, NAT64, 6to4, Teredo) is checked too.
3. The TCP connection goes to the **vetted IP** (no second lookup, so DNS rebinding can't
   swap the address), while TLS uses the real hostname for SNI and certificate checks and
   the Host header carries the hostname.
4. Redirects are followed by hand, at most 3; relative `Location` values are resolved.
5. Caps: socket timeout min(5 s, time left) set before connect and every read, 8 s overall
   (or less if the caller passes a request deadline), HTML at most 2 MB (streamed, aborted past
   the cap), content type `text/html` or `application/xhtml+xml`. Images: `image/jpeg`,
   `image/png` or `image/webp`, at most 5 MB.
6. Typed errors: `UnsafeURL`, `Blocked` (401/403/429/503 or a bot-check page), `NotHTML`,
   `NotImage`, `TooLarge`, `FetchTimeout`, `FetchFailed`.

## Outfit fallback rule (`outfits.py`)

The LLM's outfits are validated first: unknown or unavailable IDs are dropped, duplicate
items removed, and an outfit is kept only if it is **top + bottom + shoes** or
**dress + shoes**, with at most one outerwear and two accessories.

If the LLM fails, is disabled, or nothing valid survives, a deterministic fallback runs:

| Feels like | Target warmth |
|---|---|
| ≥ 24 °C | 1-2 |
| 18-24 °C | 2-3 |
| 12-18 °C | 3 |
| 5-12 °C | 4 |
| < 5 °C | 5 |

Pieces closest to the target are combined into up to 3 distinct outfits (preferring outfits
that reuse fewer pieces), and the closest-warmth outerwear is added below 15 °C. Reasons are
generic. If the closet can't form any valid outfit, the result is empty with a message naming
what's missing (e.g. "Add shoes and a bottom ...").
