// Mock auth for local work: no network, a fake user kept in localStorage.
const KEY = 'aicloset.mockUser'
const FAKE_USER = { name: 'Alex Rivera', email: 'alex@example.com', sub: 'mock-user' }

export function createMockAuth({ storage = localStorage, location = window.location } = {}) {
  const read = () => {
    try {
      return JSON.parse(storage.getItem(KEY))
    } catch {
      return null
    }
  }
  return {
    mode: 'mock',
    getUser: read,
    async signIn() {
      storage.setItem(KEY, JSON.stringify(FAKE_USER))
      location.hash = '#/closet'
    },
    async signUp() {
      return this.signIn()
    },
    async signOut() {
      storage.removeItem(KEY)
      location.hash = '#/'
    },
    async handleRedirect() {
      return { handled: false, error: null }
    },
    async getToken() {
      return read() ? 'mock-access-token' : null
    },
  }
}
