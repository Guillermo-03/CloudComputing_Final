// Cognito managed login via authorization code + PKCE, written by hand (no Amplify).
//
// Redirect URI is the site root (e.g. https://app.DOMAIN/) because Cognito callback
// URLs can't contain '#'. On load, handleRedirect() picks up ?code=&state=, swaps the
// code for tokens, then rewrites the URL to /#/closet.
import { AuthError, friendlyAuthMessage } from './errors.js'
import {
  buildAuthorizeUrl,
  createCodeChallenge,
  createCodeVerifier,
  decodeJwtPayload,
  randomString,
  safeEqual,
} from './pkce.js'

export const KEYS = {
  verifier: 'aicloset.pkce.verifier',
  state: 'aicloset.pkce.state',
  tokens: 'aicloset.tokens',
}

const REFRESH_MARGIN_MS = 60_000

export function userFromIdToken(idToken) {
  const claims = decodeJwtPayload(idToken)
  if (!claims) return null
  const email = claims.email || ''
  const name =
    claims.name ||
    [claims.given_name, claims.family_name].filter(Boolean).join(' ') ||
    claims.preferred_username ||
    (email ? email.split('@')[0] : 'You')
  return { name, email, sub: claims.sub }
}

/**
 * Checks the returned state against the stored one and clears it either way, so a
 * state value can be used at most once.
 */
export function consumeState(returned, storage = sessionStorage) {
  const expected = storage.getItem(KEYS.state)
  storage.removeItem(KEYS.state)
  return Boolean(expected) && safeEqual(expected, returned || '')
}

export function createCognitoAuth({
  domain,
  clientId,
  redirectUri,
  logoutUri,
  storage = sessionStorage,
  fetchImpl = (...args) => fetch(...args),
  location = window.location,
  history = window.history,
  now = () => Date.now(),
}) {
  const tokenUrl = `https://${domain}/oauth2/token`
  let tokens = load()
  let refreshing = null

  function load() {
    try {
      return JSON.parse(storage.getItem(KEYS.tokens)) || null
    } catch {
      return null
    }
  }

  function save(next) {
    tokens = next
    if (next) storage.setItem(KEYS.tokens, JSON.stringify(next))
    else storage.removeItem(KEYS.tokens)
  }

  function ensureConfigured() {
    if (!domain || !clientId) throw new AuthError('not_configured', friendlyAuthMessage('not_configured'))
  }

  async function postToken(params) {
    const res = await fetchImpl(tokenUrl, {
      method: 'POST',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      body: new URLSearchParams(params).toString(),
    })
    if (!res.ok) {
      let code = 'token_exchange_failed'
      try {
        code = (await res.json()).error || code
      } catch {
        /* non-JSON body */
      }
      throw new AuthError(code, friendlyAuthMessage('token_exchange_failed'))
    }
    return res.json()
  }

  function storeTokenResponse(data, previous) {
    save({
      access_token: data.access_token,
      id_token: data.id_token || previous?.id_token,
      // Cognito doesn't return a new refresh token on refresh; keep the old one.
      refresh_token: data.refresh_token || previous?.refresh_token,
      expires_at: now() + (Number(data.expires_in) || 3600) * 1000,
    })
  }

  async function redirectTo(path) {
    ensureConfigured()
    const verifier = createCodeVerifier()
    const state = randomString(32)
    storage.setItem(KEYS.verifier, verifier)
    storage.setItem(KEYS.state, state)
    const codeChallenge = await createCodeChallenge(verifier)
    location.assign(buildAuthorizeUrl({ domain, path, clientId, redirectUri, state, codeChallenge }))
  }

  return {
    mode: 'cognito',

    getUser() {
      return tokens?.id_token ? userFromIdToken(tokens.id_token) : null
    },

    signIn: () => redirectTo('/oauth2/authorize'),
    signUp: () => redirectTo('/signup'),

    async signOut() {
      save(null)
      storage.removeItem(KEYS.verifier)
      storage.removeItem(KEYS.state)
      if (!domain || !clientId) {
        location.assign('/#/')
        return
      }
      const url = new URL(`https://${domain}/logout`)
      url.search = new URLSearchParams({ client_id: clientId, logout_uri: logoutUri }).toString()
      location.assign(url.toString())
    },

    /**
     * Handles the ?code=&state= (or ?error=) that Cognito appends to the site root.
     * Returns { handled, error } and never throws.
     */
    async handleRedirect() {
      const params = new URLSearchParams(location.search)
      const code = params.get('code')
      const error = params.get('error')
      if (!code && !error) return { handled: false, error: null }

      const clean = (hash) => history.replaceState(null, '', `${location.pathname || '/'}${hash}`)

      if (error) {
        consumeState(params.get('state'), storage)
        storage.removeItem(KEYS.verifier)
        clean('#/')
        return {
          handled: true,
          error: friendlyAuthMessage(error, params.get('error_description') || undefined),
        }
      }

      const verifier = storage.getItem(KEYS.verifier)
      storage.removeItem(KEYS.verifier)
      if (!consumeState(params.get('state'), storage) || !verifier) {
        clean('#/')
        return { handled: true, error: friendlyAuthMessage('invalid_state') }
      }

      try {
        ensureConfigured()
        const data = await postToken({
          grant_type: 'authorization_code',
          client_id: clientId,
          code,
          redirect_uri: redirectUri,
          code_verifier: verifier,
        })
        storeTokenResponse(data, null)
        clean('#/closet')
        return { handled: true, error: null }
      } catch (e) {
        save(null)
        clean('#/')
        return { handled: true, error: e.message || friendlyAuthMessage('token_exchange_failed') }
      }
    },

    /** Returns a valid access token, refreshing it first if it expires within a minute. */
    async getToken() {
      if (!tokens?.access_token) return null
      if (tokens.expires_at - now() > REFRESH_MARGIN_MS) return tokens.access_token
      if (!tokens.refresh_token) {
        save(null)
        return null
      }
      if (!refreshing) {
        const previous = tokens
        refreshing = postToken({
          grant_type: 'refresh_token',
          client_id: clientId,
          refresh_token: previous.refresh_token,
        })
          .then((data) => {
            storeTokenResponse(data, previous)
            return tokens.access_token
          })
          .catch(() => {
            save(null) // refresh token expired or revoked: signed out
            return null
          })
          .finally(() => {
            refreshing = null
          })
      }
      return refreshing
    },
  }
}
