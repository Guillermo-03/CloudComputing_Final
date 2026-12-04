import { describe, expect, it, vi } from 'vitest'
import { KEYS, consumeState, createCognitoAuth, userFromIdToken } from './cognito.js'
import { base64UrlEncode } from './pkce.js'

const jwt = (claims) =>
  `e30.${base64UrlEncode(new TextEncoder().encode(JSON.stringify(claims)))}.sig`

function memoryStorage() {
  const m = new Map()
  return {
    getItem: (k) => (m.has(k) ? m.get(k) : null),
    setItem: (k, v) => m.set(k, String(v)),
    removeItem: (k) => m.delete(k),
  }
}

function setup({ search = '', fetchImpl, now = () => 1_000_000 } = {}) {
  const storage = memoryStorage()
  const location = { search, pathname: '/', assign: vi.fn() }
  const history = { replaceState: vi.fn() }
  const auth = createCognitoAuth({
    domain: 'auth.example.com',
    clientId: 'client123',
    redirectUri: 'http://localhost:5173/',
    logoutUri: 'http://localhost:5173/',
    storage,
    fetchImpl: fetchImpl || vi.fn(),
    location,
    history,
    now,
  })
  return { auth, storage, location, history }
}

const okJson = (data) => ({ ok: true, status: 200, json: async () => data })

describe('state check', () => {
  it('accepts the stored state once, then rejects reuse', () => {
    const storage = memoryStorage()
    storage.setItem(KEYS.state, 'abc123')
    expect(consumeState('abc123', storage)).toBe(true)
    expect(consumeState('abc123', storage)).toBe(false)
  })

  it('rejects a mismatched or missing state', () => {
    const storage = memoryStorage()
    storage.setItem(KEYS.state, 'abc123')
    expect(consumeState('evil', storage)).toBe(false)
    expect(consumeState(null, memoryStorage())).toBe(false)
  })
})

describe('Cognito auth', () => {
  it('signIn stores verifier and state, then redirects with a matching S256 challenge', async () => {
    const { auth, storage, location } = setup()
    await auth.signIn()
    const url = new URL(location.assign.mock.calls[0][0])
    expect(url.pathname).toBe('/oauth2/authorize')
    expect(url.searchParams.get('state')).toBe(storage.getItem(KEYS.state))
    expect(storage.getItem(KEYS.verifier)).toMatch(/^[A-Za-z0-9\-_]{43,128}$/)
    expect(url.searchParams.get('code_challenge')).toHaveLength(43)
  })

  it('signUp goes to /signup', async () => {
    const { auth, location } = setup()
    await auth.signUp()
    expect(new URL(location.assign.mock.calls[0][0]).pathname).toBe('/signup')
  })

  it('exchanges the code, stores tokens and rewrites the URL to #/closet', async () => {
    const fetchImpl = vi.fn(async () =>
      okJson({ access_token: 'AT', id_token: jwt({ name: 'Ana', email: 'ana@x.io', sub: 's1' }), refresh_token: 'RT', expires_in: 3600 }),
    )
    const { auth, storage, history } = setup({ search: '?code=CODE&state=S1', fetchImpl })
    storage.setItem(KEYS.state, 'S1')
    storage.setItem(KEYS.verifier, 'VERIFIER')

    expect(await auth.handleRedirect()).toEqual({ handled: true, error: null })

    const [url, init] = fetchImpl.mock.calls[0]
    expect(url).toBe('https://auth.example.com/oauth2/token')
    expect(init.headers['Content-Type']).toBe('application/x-www-form-urlencoded')
    expect(Object.fromEntries(new URLSearchParams(init.body))).toEqual({
      grant_type: 'authorization_code',
      client_id: 'client123',
      code: 'CODE',
      redirect_uri: 'http://localhost:5173/',
      code_verifier: 'VERIFIER',
    })
    expect(history.replaceState).toHaveBeenCalledWith(null, '', '/#/closet')
    expect(storage.getItem(KEYS.verifier)).toBeNull()
    expect(auth.getUser()).toEqual({ name: 'Ana', email: 'ana@x.io', sub: 's1' })
    expect(await auth.getToken()).toBe('AT')
  })

  it('refuses an invalid state without calling the token endpoint', async () => {
    const fetchImpl = vi.fn()
    const { auth, storage, history } = setup({ search: '?code=CODE&state=WRONG', fetchImpl })
    storage.setItem(KEYS.state, 'S1')
    storage.setItem(KEYS.verifier, 'V')
    const res = await auth.handleRedirect()
    expect(res.handled).toBe(true)
    expect(res.error).toMatch(/sign in again/i)
    expect(fetchImpl).not.toHaveBeenCalled()
    expect(history.replaceState).toHaveBeenCalledWith(null, '', '/#/')
    expect(auth.getUser()).toBeNull()
  })

  it('turns an error param into a friendly message', async () => {
    const { auth } = setup({ search: '?error=access_denied&state=S1' })
    const res = await auth.handleRedirect()
    expect(res.error).toMatch(/cancelled/i)
  })

  it('ignores a normal page load', async () => {
    const { auth } = setup({ search: '' })
    expect(await auth.handleRedirect()).toEqual({ handled: false, error: null })
  })

  it('refreshes the access token when it is about to expire, once for concurrent callers', async () => {
    let t = 1_000_000
    const fetchImpl = vi
      .fn()
      .mockResolvedValueOnce(okJson({ access_token: 'AT1', id_token: jwt({ email: 'a@b.c' }), refresh_token: 'RT', expires_in: 3600 }))
      .mockResolvedValueOnce(okJson({ access_token: 'AT2', id_token: jwt({ email: 'a@b.c' }), expires_in: 3600 }))
    const { auth, storage } = setup({ search: '?code=C&state=S', fetchImpl, now: () => t })
    storage.setItem(KEYS.state, 'S')
    storage.setItem(KEYS.verifier, 'V')
    await auth.handleRedirect()

    t += 3600_000 - 30_000 // 30 s before expiry
    const [a, b] = await Promise.all([auth.getToken(), auth.getToken()])
    expect(a).toBe('AT2')
    expect(b).toBe('AT2')
    expect(fetchImpl).toHaveBeenCalledTimes(2)
    const body = Object.fromEntries(new URLSearchParams(fetchImpl.mock.calls[1][1].body))
    expect(body).toEqual({ grant_type: 'refresh_token', client_id: 'client123', refresh_token: 'RT' })
    // Cognito omits refresh_token on refresh; the old one must be kept.
    expect(JSON.parse(storage.getItem(KEYS.tokens)).refresh_token).toBe('RT')
  })

  it('signOut clears tokens and goes to the Cognito logout endpoint', async () => {
    const { auth, storage, location } = setup()
    storage.setItem(KEYS.tokens, JSON.stringify({ access_token: 'x' }))
    await auth.signOut()
    expect(storage.getItem(KEYS.tokens)).toBeNull()
    const url = new URL(location.assign.mock.calls[0][0])
    expect(url.origin + url.pathname).toBe('https://auth.example.com/logout')
    expect(url.searchParams.get('client_id')).toBe('client123')
    expect(url.searchParams.get('logout_uri')).toBe('http://localhost:5173/')
  })

  it('builds a display name from ID token claims', () => {
    expect(userFromIdToken(jwt({ email: 'sam@x.io' })).name).toBe('sam')
    expect(userFromIdToken(jwt({ given_name: 'Sam', family_name: 'Lee', email: 'sam@x.io' })).name).toBe('Sam Lee')
  })
})
