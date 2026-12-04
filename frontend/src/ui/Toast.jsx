import { createContext, useCallback, useContext, useMemo, useRef, useState } from 'react'
import { Icon } from './Icon.jsx'

const ToastContext = createContext(null)
const ICONS = { success: 'check', error: 'alert', info: 'info' }

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([])
  const seq = useRef(0)

  const dismiss = useCallback((id) => setToasts((t) => t.filter((x) => x.id !== id)), [])

  const show = useCallback(
    ({ message, tone = 'info', ref = null, duration }) => {
      const id = ++seq.current
      setToasts((t) => [...t.slice(-3), { id, message, tone, ref }])
      const ms = duration ?? (tone === 'error' ? 7000 : 3500)
      setTimeout(() => dismiss(id), ms)
      return id
    },
    [dismiss],
  )

  const api = useMemo(
    () => ({
      show,
      success: (message) => show({ message, tone: 'success' }),
      info: (message) => show({ message, tone: 'info' }),
      /** Shows an ApiError (or any Error) with its request ID as a small "ref". */
      error: (err, fallback = 'Something went wrong.') =>
        show({ message: err?.message || fallback, tone: 'error', ref: err?.requestId || null }),
      dismiss,
    }),
    [show, dismiss],
  )

  return (
    <ToastContext.Provider value={api}>
      {children}
      <div className="toasts" aria-live="polite" aria-relevant="additions">
        {toasts.map((t) => (
          <div key={t.id} className={`toast toast--${t.tone}`} role={t.tone === 'error' ? 'alert' : 'status'}>
            <Icon name={ICONS[t.tone]} size={18} className="toast__icon" />
            <div className="toast__body">
              <p className="toast__msg">{t.message}</p>
              {t.ref && <p className="toast__ref">ref: {t.ref}</p>}
            </div>
            <button type="button" className="toast__close" onClick={() => dismiss(t.id)} aria-label="Dismiss">
              <Icon name="x" size={16} />
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  )
}

// eslint-disable-next-line react-refresh/only-export-components
export function useToast() {
  const ctx = useContext(ToastContext)
  if (!ctx) throw new Error('useToast must be used inside <ToastProvider>')
  return ctx
}
