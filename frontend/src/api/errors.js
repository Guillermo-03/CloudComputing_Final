// Maps the API error shape { error: { code, message, request_id, fields } } to an
// ApiError with a friendly message. Codes come from docs/api.md.

const FRIENDLY = {
  validation_failed: 'Some fields need a fix.',
  bad_json: 'The request was malformed. Please try again.',
  turnstile_failed: 'The human check expired. Please complete it again.',
  unsafe_url: 'That link can’t be imported. Use a public https:// store page.',
  unauthorized: 'Your session has ended. Please sign in again.',
  forbidden: 'This request was blocked. Reload the page and try again.',
  not_found: 'We couldn’t find that. It may have been deleted.',
  import_blocked: 'That store blocked our importer. Try adding the piece with a photo instead.',
  not_a_product: 'We couldn’t find a product on that page. Try the product’s own page, or use a photo.',
  rate_limited: 'You’re going a bit fast. Wait a moment and try again.',
  upstream_failed: 'A service we rely on didn’t answer in time. Please try again.',
  ai_disabled: 'AI features are paused right now. Please try again later.',
  internal: 'Something went wrong on our side. Please try again.',
  network: 'You seem to be offline, or the server can’t be reached.',
  upload_failed: 'The photo upload failed. Please try again.',
}

export class ApiError extends Error {
  constructor({ status = 0, code = 'internal', message, requestId = null, fields = null } = {}) {
    super(message || FRIENDLY[code] || FRIENDLY.internal)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.requestId = requestId
    this.fields = fields
  }
}

export function friendlyMessage(code, serverMessage) {
  // Server messages for these codes are written for users (e.g. what's missing).
  const preferServer = ['import_blocked', 'not_a_product', 'validation_failed']
  if (serverMessage && preferServer.includes(code)) return serverMessage
  return FRIENDLY[code] || serverMessage || FRIENDLY.internal
}

/** Builds an ApiError from a fetch Response whose status is not ok. */
export async function errorFromResponse(res) {
  let body = null
  try {
    body = await res.json()
  } catch {
    /* empty or non-JSON body (e.g. API Gateway 401) */
  }
  const e = body?.error || {}
  const code = e.code || codeForStatus(res.status)
  return new ApiError({
    status: res.status,
    code,
    message: friendlyMessage(code, e.message),
    requestId: e.request_id || res.headers?.get?.('X-Request-Id') || null,
    fields: e.fields || null,
  })
}

function codeForStatus(status) {
  if (status === 401) return 'unauthorized'
  if (status === 403) return 'forbidden'
  if (status === 404) return 'not_found'
  if (status === 429) return 'rate_limited'
  if (status === 502 || status === 504) return 'upstream_failed'
  if (status === 503) return 'ai_disabled'
  return 'internal'
}
