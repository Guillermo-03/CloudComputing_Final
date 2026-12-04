export class AuthError extends Error {
  constructor(code, message) {
    super(message)
    this.name = 'AuthError'
    this.code = code
  }
}

const FRIENDLY = {
  access_denied: 'Sign-in was cancelled. You can try again whenever you like.',
  invalid_state: 'That sign-in link expired or came from another tab. Please sign in again.',
  token_exchange_failed: "We couldn't finish signing you in. Please try again.",
  not_configured: 'Sign-in is not configured yet. Check the Cognito settings.',
}

export function friendlyAuthMessage(code, fallback) {
  return FRIENDLY[code] || fallback || 'Something went wrong while signing in. Please try again.'
}
