import { useCallback, useEffect, useMemo, useState } from 'react'
import { api } from '../api/index.js'
import { AVAILABILITY, CATEGORIES } from '../lib/catalog.js'
import { Button } from '../ui/Button.jsx'
import { Chip } from '../ui/Chip.jsx'
import { EmptyState } from '../ui/EmptyState.jsx'
import { Select } from '../ui/Field.jsx'
import { useToast } from '../ui/Toast.jsx'
import { ItemCard, ItemCardSkeleton } from './ItemCard.jsx'

export function ClosetPage() {
  const toast = useToast()
  const [items, setItems] = useState(null)
  const [error, setError] = useState(null)
  const [category, setCategory] = useState('')
  const [availability, setAvailability] = useState('')
  const [pending, setPending] = useState({})

  const load = useCallback(() => api.listItems().then(setItems, setError), [])
  useEffect(() => {
    load()
  }, [load])
  const retry = () => {
    setError(null)
    load()
  }

  const counts = useMemo(() => {
    const c = {}
    for (const i of items || []) c[i.category] = (c[i.category] || 0) + 1
    return c
  }, [items])

  const visible = useMemo(
    () =>
      (items || []).filter(
        (i) => (!category || i.category === category) && (!availability || i.availability === availability),
      ),
    [items, category, availability],
  )

  async function changeAvailability(item, value) {
    const before = item.availability
    setPending((p) => ({ ...p, [item.id]: true }))
    setItems((list) => list.map((i) => (i.id === item.id ? { ...i, availability: value } : i)))
    try {
      const saved = await api.updateItem(item.id, { availability: value })
      setItems((list) => list.map((i) => (i.id === item.id ? saved : i)))
    } catch (e) {
      setItems((list) => list.map((i) => (i.id === item.id ? { ...i, availability: before } : i)))
      toast.error(e)
    } finally {
      setPending((p) => ({ ...p, [item.id]: false }))
    }
  }

  const readyCount = (items || []).filter((i) => i.availability === 'available').length
  const filtered = Boolean(category || availability)

  return (
    <div className="container">
      <header className="page-head">
        <div>
          <p className="eyebrow">Closet</p>
          <h1 className="page-title">Your pieces</h1>
          {items && (
            <p className="page-sub">
              {items.length} {items.length === 1 ? 'piece' : 'pieces'} · {readyCount} ready to wear
            </p>
          )}
        </div>
        <Button to="/closet/add" icon="plus" className="hide-sm">
          Add piece
        </Button>
      </header>

      {items && items.length > 0 && (
        <div className="filters">
          <div className="chip-row" role="group" aria-label="Filter by category">
            <Chip selected={!category} onClick={() => setCategory('')} count={items.length}>
              All
            </Chip>
            {CATEGORIES.map((c) => (
              <Chip key={c.value} selected={category === c.value} onClick={() => setCategory(category === c.value ? '' : c.value)} count={counts[c.value] || 0}>
                {c.label}
              </Chip>
            ))}
          </div>
          <Select
            className="filters__select"
            label="Availability"
            value={availability}
            onChange={(e) => setAvailability(e.target.value)}
            options={[{ value: '', label: 'Any availability' }, ...AVAILABILITY.map((a) => ({ value: a.value, label: a.label }))]}
          />
        </div>
      )}

      {error ? (
        <EmptyState icon="alert" tone="error" title="Your closet didn’t load" action={<Button onClick={retry} icon="refresh" variant="secondary">Try again</Button>}>
          <p>{error.message}</p>
          {error.requestId && <p className="muted small">ref: {error.requestId}</p>}
        </EmptyState>
      ) : !items ? (
        <div className="item-grid" aria-busy="true" aria-label="Loading your closet">
          {Array.from({ length: 8 }, (_, i) => (
            <ItemCardSkeleton key={i} />
          ))}
        </div>
      ) : items.length === 0 ? (
        <EmptyState title="Your closet is empty" action={<Button to="/closet/add" icon="plus">Add your first piece</Button>}>
          <p>Paste a product link or snap a photo. AI fills in the details for you.</p>
        </EmptyState>
      ) : visible.length === 0 ? (
        <EmptyState
          icon="filter"
          title="Nothing matches these filters"
          action={
            <Button variant="secondary" onClick={() => { setCategory(''); setAvailability('') }}>
              Clear filters
            </Button>
          }
        >
          <p>Try another category, or add a new piece.</p>
        </EmptyState>
      ) : (
        <>
          {filtered && <p className="sr-only" role="status">{visible.length} pieces shown</p>}
          <div className="item-grid">
            {visible.map((item) => (
              <ItemCard key={item.id} item={item} onAvailability={changeAvailability} pending={pending[item.id]} />
            ))}
          </div>
        </>
      )}
    </div>
  )
}
