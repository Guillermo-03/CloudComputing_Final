import { useMemo, useState } from 'react'
import { AVAILABILITY, CATEGORIES } from '../lib/catalog.js'
import { Button } from '../ui/Button.jsx'
import { Chip } from '../ui/Chip.jsx'
import { EmptyState } from '../ui/EmptyState.jsx'
import { Select } from '../ui/Field.jsx'
import { useCloset } from './ClosetStore.jsx'
import { ItemCard, ItemCardSkeleton } from './ItemCard.jsx'

/** Left column of the workspace: filters, the + button and the grid of pieces. */
export function ClosetPane({ selectedId, highlightIds, onSelect, onAdd }) {
  const { items, error, pending, reload, setAvailability } = useCloset()
  const [category, setCategory] = useState('')
  const [availFilter, setAvailFilter] = useState('')

  const counts = useMemo(() => {
    const c = {}
    for (const i of items || []) c[i.category] = (c[i.category] || 0) + 1
    return c
  }, [items])

  const visible = useMemo(
    () =>
      (items || []).filter(
        (i) => (!category || i.category === category) && (!availFilter || i.availability === availFilter),
      ),
    [items, category, availFilter],
  )

  const readyCount = (items || []).filter((i) => i.availability === 'available').length
  const filtered = Boolean(category || availFilter)
  const highlighting = highlightIds && highlightIds.size > 0

  return (
    <section className="closet-pane" aria-labelledby="closet-title">
      <header className="pane-head">
        <div>
          <h1 className="pane-title" id="closet-title">
            My closet
          </h1>
          <p className="pane-sub">
            {items
              ? `${items.length} ${items.length === 1 ? 'piece' : 'pieces'} · ${readyCount} ready to wear`
              : 'Loading your pieces…'}
          </p>
        </div>
        <Button icon="plus" onClick={onAdd} aria-label="Add a piece" title="Add a piece" className="pane-head__add">
          Add
        </Button>
      </header>

      {items && items.length > 0 && (
        <div className="filters">
          <div className="chip-row" role="group" aria-label="Filter by category">
            <Chip selected={!category} onClick={() => setCategory('')} count={items.length}>
              All
            </Chip>
            {CATEGORIES.map((c) => (
              <Chip
                key={c.value}
                selected={category === c.value}
                onClick={() => setCategory(category === c.value ? '' : c.value)}
                count={counts[c.value] || 0}
              >
                {c.label}
              </Chip>
            ))}
          </div>
          <Select
            className="filters__select"
            label="Availability"
            value={availFilter}
            onChange={(e) => setAvailFilter(e.target.value)}
            options={[{ value: '', label: 'Any availability' }, ...AVAILABILITY.map((a) => ({ value: a.value, label: a.label }))]}
          />
        </div>
      )}

      {error ? (
        <EmptyState
          icon="alert"
          tone="error"
          title="Your closet didn’t load"
          action={
            <Button onClick={reload} icon="refresh" variant="secondary">
              Try again
            </Button>
          }
        >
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
        <EmptyState
          title="Your closet is empty"
          action={
            <Button onClick={onAdd} icon="plus">
              Add your first piece
            </Button>
          }
        >
          <p>Tap + to paste a product link or snap a photo. AI fills in the details for you.</p>
        </EmptyState>
      ) : visible.length === 0 ? (
        <EmptyState
          icon="filter"
          title="Nothing matches these filters"
          action={
            <Button
              variant="secondary"
              onClick={() => {
                setCategory('')
                setAvailFilter('')
              }}
            >
              Clear filters
            </Button>
          }
        >
          <p>Try another category, or add a new piece with +.</p>
        </EmptyState>
      ) : (
        <>
          {filtered && (
            <p className="sr-only" role="status">
              {visible.length} pieces shown
            </p>
          )}
          <div className={`item-grid ${highlighting ? 'item-grid--highlighting' : ''}`}>
            {visible.map((item) => (
              <ItemCard
                key={item.id}
                item={item}
                onSelect={onSelect}
                onAvailability={setAvailability}
                pending={pending[item.id]}
                selected={item.id === selectedId}
                highlighted={highlighting && highlightIds.has(item.id)}
              />
            ))}
          </div>
        </>
      )}
    </section>
  )
}
