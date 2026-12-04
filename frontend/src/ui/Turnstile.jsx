import { forwardRef, useEffect, useImperativeHandle, useRef, useState } from 'react'
import { config } from '../lib/config.js'

const SCRIPT_SRC = 'https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit'
let scriptPromise = null

/** Loads the Turnstile script once per page. */
function loadTurnstile() {
  if (window.turnstile) return Promise.resolve(window.turnstile)
  if (!scriptPromise) {
    scriptPromise = new Promise((resolve, reject) => {
      const s = document.createElement('script')
      s.src = SCRIPT_SRC
      s.async = true
      s.defer = true
      s.onload = () => (window.turnstile ? resolve(window.turnstile) : reject(new Error('turnstile missing')))
      s.onerror = () => {
        scriptPromise = null
        s.remove()
        reject(new Error('Could not load the human check.'))
      }
      document.head.appendChild(s)
    })
  }
  return scriptPromise
}

/**
 * Explicitly rendered Cloudflare Turnstile widget.
 * Props: onToken(token|null). Ref: reset() — tokens are single-use, so reset after each submit.
 */
export const Turnstile = forwardRef(function Turnstile({ onToken, action }, ref) {
  const box = useRef(null)
  const widgetId = useRef(null)
  const onTokenRef = useRef(onToken)
  const [status, setStatus] = useState('loading')

  useEffect(() => {
    onTokenRef.current = onToken
  }, [onToken])

  useImperativeHandle(ref, () => ({
    reset() {
      onTokenRef.current?.(null)
      if (widgetId.current !== null && window.turnstile) window.turnstile.reset(widgetId.current)
      else if (status === 'offline') setTimeout(() => onTokenRef.current?.('mock-turnstile-token'), 300)
    },
  }))

  useEffect(() => {
    let cancelled = false
    const sitekey = config.turnstileSiteKey
    if (!sitekey) {
      setStatus('missing')
      return undefined
    }
    loadTurnstile()
      .then((ts) => {
        if (cancelled || !box.current) return
        widgetId.current = ts.render(box.current, {
          sitekey,
          action,
          theme: 'auto',
          size: 'flexible',
          callback: (t) => onTokenRef.current?.(t),
          'expired-callback': () => onTokenRef.current?.(null),
          'error-callback': () => {
            onTokenRef.current?.(null)
            return false
          },
        })
        setStatus('ready')
      })
      .catch(() => {
        if (cancelled) return
        if (config.apiMode === 'mock') {
          // Offline dev: the mock API accepts any token, so don't block the flow.
          setStatus('offline')
          onTokenRef.current?.('mock-turnstile-token')
        } else {
          setStatus('error')
        }
      })
    return () => {
      cancelled = true
      if (widgetId.current !== null && window.turnstile) {
        try {
          window.turnstile.remove(widgetId.current)
        } catch {
          /* already gone */
        }
      }
      widgetId.current = null
    }
  }, [action])

  return (
    <div className="turnstile">
      <div ref={box} className="turnstile__box" />
      {status === 'loading' && <p className="turnstile__note">Loading a quick human check…</p>}
      {status === 'offline' && <p className="turnstile__note">Human check skipped (offline mock mode).</p>}
      {status === 'error' && (
        <p className="turnstile__note turnstile__note--error">
          The human check couldn’t load. Check your connection or disable blockers, then reload.
        </p>
      )}
      {status === 'missing' && (
        <p className="turnstile__note turnstile__note--error">Turnstile site key is not configured.</p>
      )}
    </div>
  )
})
