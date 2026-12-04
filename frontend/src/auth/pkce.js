// Hand-written OAuth 2.0 authorization code + PKCE helpers (RFC 7636). No SDK.

export function base64UrlEncode(bytes) {
  let bin = ''
  for (const b of bytes) bin += String.fromCharCode(b)
  return btoa(bin).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')
}

export function base64UrlDecodeToString(input) {
  const b64 = input.replace(/-/g, '+').replace(/_/g, '/')
  const padded = b64 + '='.repeat((4 - (b64.length % 4)) % 4)
  const bin = atob(padded)
  const bytes = Uint8Array.from(bin, (ch) => ch.charCodeAt(0))
  return new TextDecoder().decode(bytes)
}

/** Random URL-safe string from `byteLength` random bytes (32 bytes -> 43 chars). */
export function randomString(byteLength = 32) {
  return base64UrlEncode(crypto.getRandomValues(new Uint8Array(byteLength)))
}

/** Code verifier: 43-128 chars from the unreserved set. 48 bytes -> 64 chars. */
export function createCodeVerifier() {
  return randomString(48)
}

/** S256 code challenge: base64url(SHA-256(verifier)). */
export async function createCodeChallenge(verifier) {
  const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(verifier))
  return base64UrlEncode(new Uint8Array(digest))
}

/**
 * Builds the managed-login URL. `path` is '/oauth2/authorize' for sign-in or
 * '/signup' for sign-up; both take the same parameters.
 */
export function buildAuthorizeUrl({ domain, path = '/oauth2/authorize', clientId, redirectUri, state, codeChallenge }) {
  const url = new URL(`https://${domain}${path}`)
  url.search = new URLSearchParams({
    response_type: 'code',
    client_id: clientId,
    redirect_uri: redirectUri,
    scope: 'openid email profile',
    state,
    code_challenge: codeChallenge,
    code_challenge_method: 'S256',
  }).toString()
  return url.toString()
}

/** Constant-time-ish string compare; avoids early exit on the first mismatch. */
export function safeEqual(a, b) {
  if (typeof a !== 'string' || typeof b !== 'string' || a.length !== b.length) return false
  let diff = 0
  for (let i = 0; i < a.length; i++) diff |= a.charCodeAt(i) ^ b.charCodeAt(i)
  return diff === 0
}

/** Decodes a JWT payload without verifying it (API Gateway verifies tokens). */
export function decodeJwtPayload(token) {
  if (typeof token !== 'string') return null
  const parts = token.split('.')
  if (parts.length !== 3) return null
  try {
    return JSON.parse(base64UrlDecodeToString(parts[1]))
  } catch {
    return null
  }
}
