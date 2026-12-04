import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { auth } from './auth/index.js'
import { App } from './app/App.jsx'
import './ui/tokens.css'
import './ui/base.css'
import './ui/components.css'
import './app/app.css'

async function start() {
  // Finish a Cognito sign-in (?code=&state=) before the hash router reads the URL.
  const { error } = await auth.handleRedirect()
  createRoot(document.getElementById('root')).render(
    <StrictMode>
      <App auth={auth} initialAuthError={error} />
    </StrictMode>,
  )
}

start()
