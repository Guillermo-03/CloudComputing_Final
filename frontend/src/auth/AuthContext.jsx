import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'

import { AUTH_EXPIRED_EVENT } from './events.js'

const AuthContext = createContext(null)

/**
 * Exposes { user, signIn, signUp, signOut, getToken, error, clearError }.
 * `initialError` carries a friendly message from the sign-in redirect, if any.
 */
export function AuthProvider({ auth, initialError = null, children }) {
  const [user, setUser] = useState(() => auth.getUser())
  const [error, setError] = useState(initialError)

  useEffect(() => {
    // The API reports a missing or rejected token: the session is over.
    const onExpired = () => {
      setUser(null)
      setError('Your session ended. Please sign in again.')
    }
    window.addEventListener(AUTH_EXPIRED_EVENT, onExpired)
    return () => window.removeEventListener(AUTH_EXPIRED_EVENT, onExpired)
  }, [])

  useEffect(() => {
    // Keep state in sync when another tab signs out (mock mode uses localStorage).
    const onStorage = () => setUser(auth.getUser())
    window.addEventListener('storage', onStorage)
    return () => window.removeEventListener('storage', onStorage)
  }, [auth])

  const signIn = useCallback(async () => {
    try {
      await auth.signIn()
      setUser(auth.getUser())
    } catch (e) {
      setError(e.message)
    }
  }, [auth])

  const signUp = useCallback(async () => {
    try {
      await auth.signUp()
      setUser(auth.getUser())
    } catch (e) {
      setError(e.message)
    }
  }, [auth])

  const signOut = useCallback(async () => {
    await auth.signOut()
    setUser(null)
  }, [auth])

  const getToken = useCallback(async () => {
    const token = await auth.getToken()
    if (!token) setUser(null)
    return token
  }, [auth])

  const value = useMemo(
    () => ({ user, mode: auth.mode, signIn, signUp, signOut, getToken, error, clearError: () => setError(null) }),
    [user, auth.mode, signIn, signUp, signOut, getToken, error],
  )
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

// eslint-disable-next-line react-refresh/only-export-components
export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside <AuthProvider>')
  return ctx
}
