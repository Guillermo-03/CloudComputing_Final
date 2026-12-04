import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react'
import { api } from '../api/index.js'
import { useToast } from '../ui/Toast.jsx'

const ClosetContext = createContext(null)

/**
 * One closet for the whole workspace: loaded once, then updated in place on
 * create, update, delete and availability changes so the grid and the panel agree.
 */
export function ClosetProvider({ children, client = api }) {
  const toast = useToast()
  const [items, setItems] = useState(null)
  const [error, setError] = useState(null)
  const [pending, setPending] = useState({})
  const live = useRef(true)

  const fetchItems = useCallback(
    () =>
      client.listItems().then(
        (list) => live.current && setItems(list),
        (e) => live.current && setError(e),
      ),
    [client],
  )
  const load = useCallback(() => {
    setError(null)
    return fetchItems()
  }, [fetchItems])

  useEffect(() => {
    live.current = true
    fetchItems()
    return () => {
      live.current = false
    }
  }, [fetchItems])

  const add = useCallback((item) => setItems((list) => [item, ...(list || []).filter((i) => i.id !== item.id)]), [])
  const replace = useCallback((item) => setItems((list) => (list || []).map((i) => (i.id === item.id ? item : i))), [])
  const remove = useCallback((id) => setItems((list) => (list || []).filter((i) => i.id !== id)), [])

  const setAvailability = useCallback(
    async (item, value) => {
      if (item.availability === value) return
      const before = item.availability
      setPending((p) => ({ ...p, [item.id]: true }))
      setItems((list) => list.map((i) => (i.id === item.id ? { ...i, availability: value } : i)))
      try {
        const saved = await client.updateItem(item.id, { availability: value })
        setItems((list) => list.map((i) => (i.id === item.id ? saved : i)))
      } catch (e) {
        setItems((list) => list.map((i) => (i.id === item.id ? { ...i, availability: before } : i)))
        toast.error(e)
      } finally {
        setPending((p) => ({ ...p, [item.id]: false }))
      }
    },
    [client, toast],
  )

  const value = useMemo(
    () => ({ items, error, pending, reload: load, add, replace, remove, setAvailability }),
    [items, error, pending, load, add, replace, remove, setAvailability],
  )
  return <ClosetContext.Provider value={value}>{children}</ClosetContext.Provider>
}

// eslint-disable-next-line react-refresh/only-export-components
export function useCloset() {
  const ctx = useContext(ClosetContext)
  if (!ctx) throw new Error('useCloset must be used inside <ClosetProvider>')
  return ctx
}
