import { useEffect, useRef, useState } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'
import { useAuth } from '../auth/AuthContext.jsx'
import { Button } from '../ui/Button.jsx'
import { Icon } from '../ui/Icon.jsx'
import { useTheme } from './theme.jsx'

const NAV = [
  { to: '/closet', label: 'Closet', icon: 'hanger', end: true },
  { to: '/today', label: 'Today', icon: 'sparkle' },
  { to: '/saved', label: 'Saved', icon: 'bookmark' },
]

export function Brand({ to = '/closet' }) {
  return (
    <Link to={to} className="brand" aria-label="AI Closet home">
      <span className="brand__mark" aria-hidden="true">
        <Icon name="hanger" size={18} strokeWidth={2} />
      </span>
      <span className="brand__name">
        AI <em>Closet</em>
      </span>
    </Link>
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

function UserMenu() {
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

export function Shell() {
  const { pathname } = useLocation()
  useEffect(() => {
    window.scrollTo?.({ top: 0 })
  }, [pathname])

  return (
    <div className="shell">
      <a className="skip-link" href="#main" onClick={(e) => { e.preventDefault(); document.getElementById('main')?.focus() }}>
        Skip to content
      </a>
      <header className="topbar">
        <div className="topbar__inner">
          <Brand />
          <nav className="topnav" aria-label="Main">
            {NAV.map((n) => (
              <NavLink key={n.to} to={n.to} end={n.end} className="topnav__link">
                {n.label}
              </NavLink>
            ))}
          </nav>
          <div className="topbar__actions">
            <Button to="/closet/add" size="sm" icon="plus" className="hide-sm">
              Add piece
            </Button>
            <ThemeToggle />
            <UserMenu />
          </div>
        </div>
      </header>
      <main className="page" id="main" tabIndex={-1}>
        <Outlet />
      </main>
      <nav className="bottomnav" aria-label="Main">
        {NAV.slice(0, 1).map((n) => (
          <NavLink key={n.to} to={n.to} end className="bottomnav__link">
            <Icon name={n.icon} size={22} />
            <span>{n.label}</span>
          </NavLink>
        ))}
        <NavLink to="/closet/add" className="bottomnav__link bottomnav__link--add">
          <span className="bottomnav__plus">
            <Icon name="plus" size={22} strokeWidth={2.2} />
          </span>
          <span>Add</span>
        </NavLink>
        {NAV.slice(1).map((n) => (
          <NavLink key={n.to} to={n.to} className="bottomnav__link">
            <Icon name={n.icon} size={22} />
            <span>{n.label}</span>
          </NavLink>
        ))}
      </nav>
    </div>
  )
}
