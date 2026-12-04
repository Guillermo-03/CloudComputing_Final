// All VITE_ values are public: they end up in the bundle. Never put secrets here.
const env = import.meta.env

export const TURNSTILE_TEST_SITE_KEY = '1x00000000000000000000AA'

const apiMode = env.VITE_API_MODE === 'live' ? 'live' : 'mock'
const authMode = env.VITE_AUTH_MODE === 'cognito' ? 'cognito' : 'mock'

function siteRoot() {
  return typeof window === 'undefined' ? 'http://localhost:5173/' : `${window.location.origin}/`
}

export const config = {
  apiMode,
  authMode,
  apiBaseUrl: (env.VITE_API_BASE_URL || '').replace(/\/+$/, ''),
  cognito: {
    domain: (env.VITE_COGNITO_DOMAIN || '').replace(/^https?:\/\//, '').replace(/\/+$/, ''),
    clientId: env.VITE_COGNITO_CLIENT_ID || '',
    redirectUri: env.VITE_COGNITO_REDIRECT_URI || siteRoot(),
    logoutUri: env.VITE_COGNITO_LOGOUT_URI || siteRoot(),
  },
  turnstileSiteKey:
    env.VITE_TURNSTILE_SITE_KEY || (apiMode === 'mock' ? TURNSTILE_TEST_SITE_KEY : ''),
}
