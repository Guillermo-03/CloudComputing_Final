import { useEffect, useRef, useState } from 'react'
import { useAuth } from '../auth/AuthContext.jsx'
import { Icon } from '../ui/Icon.jsx'
import { useTheme } from './theme.jsx'

/** App name. With onClick it is a button (e.g. back to Today); otherwise plain text. */
export function Brand({ onClick }) {
  const inner = (
    <>
      <span className="brand__mark" aria-hidden="true">
        <Icon name="hanger" size={18} strokeWidth={2} />
      </span>
      <span className="brand__name">
        AI <em>Closet</em>
      </span>
    </>
  )
  if (!onClick) return <span className="brand">{inner}</span>
  return (
    <button type="button" className="brand brand--btn" onClick={onClick} aria-label="AI Closet home">
      {inner}
    </button>
  )
}

export function ThemeToggle() {
  const { theme, toggle } = useTheme()
  const next = theme === 'dark' ? 'light' : 'dark'
  return (
    <button type="button" className="icon-btn" onClick={toggle} aria-label={`Switch to ${next} theme`} title={`Switch to ${next} theme`}>
      <Icon name={theme === 'dark' ? 'sun' : 'moon'} size={20} />
    </button>
  )
}

function initials(name = '') {
  return name.split(/\s+/).filter(Boolean).slice(0, 2).map((p) => p[0].toUpperCase()).join('') || '?'
}

export function UserMenu() {
  const { user, signOut } = useAuth()
  const [open, setOpen] = useState(false)
  const ref = useRef(null)

  useEffect(() => {
    if (!open) return undefined
    const onDown = (e) => !ref.current?.contains(e.target) && setOpen(false)
    const onKey = (e) => e.key === 'Escape' && setOpen(false)
    document.addEventListener('pointerdown', onDown)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('pointerdown', onDown)
      document.removeEventListener('keydown', onKey)
    }
  }, [open])

  return (
    <div className="user-menu" ref={ref}>
      <button
        type="button"
        className="avatar-btn"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label={`Account menu for ${user?.name}`}
        onClick={() => setOpen((o) => !o)}
      >
        <span className="avatar">{initials(user?.name)}</span>
      </button>
      {open && (
        <div className="user-menu__panel" role="menu">
          <div className="user-menu__who">
            <span className="avatar avatar--lg">{initials(user?.name)}</span>
            <div>
              <p className="user-menu__name">{user?.name}</p>
              <p className="user-menu__email">{user?.email}</p>
            </div>
          </div>
          <button type="button" role="menuitem" className="user-menu__item" onClick={signOut}>
            <Icon name="logout" size={18} /> Sign out
          </button>
        </div>
      )}
    </div>
  )
}

export function AppHeader({ onHome }) {
  return (
    <header className="topbar">
      <div className="topbar__inner">
        <Brand onClick={onHome} />
        <div className="topbar__actions">
          <ThemeToggle />
          <UserMenu />
        </div>
      </div>
    </header>
  )
}
