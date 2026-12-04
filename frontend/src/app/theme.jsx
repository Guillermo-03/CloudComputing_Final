import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'

const KEY = 'aicloset.theme'
const ThemeContext = createContext(null)
const media = () => window.matchMedia?.('(prefers-color-scheme: dark)')
const systemTheme = () => (media()?.matches ? 'dark' : 'light')

function stored() {
  try {
    const t = localStorage.getItem(KEY)
    return t === 'light' || t === 'dark' ? t : null
  } catch {
    return null
  }
}

/** Follows the system theme until the user picks one with toggle(). */
export function ThemeProvider({ children }) {
  const [choice, setChoice] = useState(stored)
  const [system, setSystem] = useState(systemTheme)

  useEffect(() => {
    const m = media()
    if (!m) return undefined
    const on = () => setSystem(m.matches ? 'dark' : 'light')
    m.addEventListener?.('change', on)
    return () => m.removeEventListener?.('change', on)
  }, [])

  useEffect(() => {
    const root = document.documentElement
    if (choice) root.dataset.theme = choice
    else delete root.dataset.theme
  }, [choice])

  const theme = choice || system
  const toggle = useCallback(() => {
    const next = theme === 'dark' ? 'light' : 'dark'
    // Picking the system's own theme goes back to following the system.
    const save = next === systemTheme() ? null : next
    try {
      if (save) localStorage.setItem(KEY, save)
      else localStorage.removeItem(KEY)
    } catch {
      /* storage blocked */
    }
    setChoice(save)
  }, [theme])

  const value = useMemo(() => ({ theme, toggle }), [theme, toggle])
  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>
}

// eslint-disable-next-line react-refresh/only-export-components
export function useTheme() {
  return useContext(ThemeContext) || { theme: 'light', toggle: () => {} }
}
