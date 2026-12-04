// One API interface, two adapters, switched by VITE_API_MODE=mock|live.
import { AUTH_EXPIRED_EVENT, auth } from '../auth/index.js'
import { config } from '../lib/config.js'
import { createLiveApi } from './live.js'
import { createMockApi } from './mock.js'

export { ApiError } from './errors.js'

export const api =
  config.apiMode === 'live'
    ? createLiveApi({
        baseUrl: config.apiBaseUrl,
        getToken: () => auth.getToken(),
        // AuthProvider listens and returns the user to the landing page.
        onUnauthorized: () => window.dispatchEvent(new Event(AUTH_EXPIRED_EVENT)),
      })
    : createMockApi()

