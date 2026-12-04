// Picks the auth implementation from VITE_AUTH_MODE. Both expose the same interface:
// signIn(), signUp(), signOut(), getToken(), getUser(), handleRedirect().
import { config } from '../lib/config.js'
import { createCognitoAuth } from './cognito.js'
import { createMockAuth } from './mock.js'

export { AUTH_EXPIRED_EVENT } from './events.js'

export const auth =
  config.authMode === 'cognito' ? createCognitoAuth(config.cognito) : createMockAuth()
