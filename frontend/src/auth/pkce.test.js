import { describe, expect, it } from 'vitest'
import {
  base64UrlEncode,
  buildAuthorizeUrl,
  createCodeChallenge,
  createCodeVerifier,
  decodeJwtPayload,
  randomString,
  safeEqual,
} from './pkce.js'

const b64url = (obj) => base64UrlEncode(new TextEncoder().encode(JSON.stringify(obj)))

describe('PKCE helpers', () => {
  it('derives the RFC 7636 appendix B S256 challenge', async () => {
    const verifier = 'dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk'
    expect(await createCodeChallenge(verifier)).toBe('E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM')
  })

  it('creates verifiers of valid length and charset, and never repeats', () => {
    const a = createCodeVerifier()
    const b = createCodeVerifier()
    expect(a).toMatch(/^[A-Za-z0-9\-_]{43,128}$/)
    expect(a).not.toBe(b)
    expect(randomString(32)).toHaveLength(43)
  })

  it('builds the authorize URL with every required parameter', () => {
    const url = new URL(
      buildAuthorizeUrl({
        domain: 'auth.example.com',
        clientId: 'client123',
        redirectUri: 'http://localhost:5173/',
        state: 'st',
        codeChallenge: 'ch',
      }),
    )
    expect(url.origin + url.pathname).toBe('https://auth.example.com/oauth2/authorize')
    expect(Object.fromEntries(url.searchParams)).toEqual({
      response_type: 'code',
      client_id: 'client123',
      redirect_uri: 'http://localhost:5173/',
      scope: 'openid email profile',
      state: 'st',
      code_challenge: 'ch',
      code_challenge_method: 'S256',
    })
  })

  it('uses /signup for sign-up with the same parameters', () => {
    const url = new URL(
      buildAuthorizeUrl({ domain: 'a.b', path: '/signup', clientId: 'c', redirectUri: 'https://x/', state: 's', codeChallenge: 'h' }),
    )
    expect(url.pathname).toBe('/signup')
    expect(url.searchParams.get('code_challenge_method')).toBe('S256')
  })

  it('decodes a JWT payload with base64url and UTF-8', () => {
    const token = `${b64url({ alg: 'RS256' })}.${b64url({ name: 'José Ñúñez', email: 'j@x.io' })}.sig`
    expect(decodeJwtPayload(token)).toEqual({ name: 'José Ñúñez', email: 'j@x.io' })
    expect(decodeJwtPayload('not-a-jwt')).toBeNull()
    expect(decodeJwtPayload('a.!!!.c')).toBeNull()
  })

  it('compares states safely', () => {
    expect(safeEqual('abc', 'abc')).toBe(true)
    expect(safeEqual('abc', 'abd')).toBe(false)
    expect(safeEqual('abc', 'ab')).toBe(false)
    expect(safeEqual(null, 'ab')).toBe(false)
  })
})
