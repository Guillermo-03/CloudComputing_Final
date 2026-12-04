// One API interface, two adapters, switched by VITE_API_MODE=mock|live.
import { auth } from '../auth/index.js'
import { config } from '../lib/config.js'
import { createLiveApi } from './live.js'
import { createMockApi } from './mock.js'

export { ApiError } from './errors.js'

export const api =
  config.apiMode === 'live'
    ? createLiveApi({ baseUrl: config.apiBaseUrl, getToken: () => auth.getToken() })
    : createMockApi()

