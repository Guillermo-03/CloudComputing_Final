import { useEffect } from 'react'
import { AuthProvider, useAuth } from '../auth/AuthContext.jsx'
import { ClosetProvider } from '../closet/ClosetStore.jsx'
import { GarmentDefs } from '../ui/GarmentArt.jsx'
import { ToastProvider } from '../ui/Toast.jsx'
import { Landing } from './Landing.jsx'
import { ThemeProvider } from './theme.jsx'
import { Workspace } from './Workspace.jsx'

/** Signed out: the landing page. Signed in: the workspace. No routes; the URL stays `/`. */
function Root() {
  const { user } = useAuth()
  const signedIn = Boolean(user)
  useEffect(() => {
    window.scrollTo?.({ top: 0 })
  }, [signedIn])
  if (!user) return <Landing />
  return (
    <ClosetProvider key={user.sub || user.email}>
      <Workspace />
    </ClosetProvider>
  )
}

export function App({ auth, initialAuthError = null }) {
  return (
    <ThemeProvider>
      <AuthProvider auth={auth} initialError={initialAuthError}>
        <ToastProvider>
          <GarmentDefs />
          <Root />
        </ToastProvider>
      </AuthProvider>
    </ThemeProvider>
  )
}
