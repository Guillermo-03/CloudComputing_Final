import { useCallback, useEffect, useState } from 'react'
import { api } from '../api/index.js'
import { Button } from '../ui/Button.jsx'
import { EmptyState } from '../ui/EmptyState.jsx'
import { PageLoader } from '../ui/Spinner.jsx'
import { OutfitCard } from './OutfitCard.jsx'

export function SavedPanel({ onOpenItem, onHighlight, onToday }) {
  const [outfits, setOutfits] = useState(null)
  const [error, setError] = useState(null)

  const load = useCallback(() => api.listOutfits({ saved: true }).then(setOutfits, setError), [])
  useEffect(() => {
    load()
  }, [load])
  const retry = () => {
    setError(null)
    load()
  }

  if (error) {
    return (
      <EmptyState icon="alert" tone="error" title="Saved outfits didn’t load" action={<Button variant="secondary" icon="refresh" onClick={retry}>Try again</Button>}>
        <p>{error.message}</p>
        {error.requestId && <p className="muted small">ref: {error.requestId}</p>}
      </EmptyState>
    )
  }
  if (!outfits) return <PageLoader label="Loading saved outfits" />
  if (outfits.length === 0) {
    return (
      <EmptyState icon="bookmark" title="No saved outfits yet" action={<Button onClick={onToday} icon="sparkle">Build today’s outfit</Button>}>
        <p>Tap Save on a look you like and it will wait for you here.</p>
      </EmptyState>
    )
  }
  return (
    <>
      <p className="pane-sub saved-count">
        {outfits.length} saved {outfits.length === 1 ? 'outfit' : 'outfits'}
      </p>
      {/* Unsaving keeps the card on screen until the next visit, so a mis-tap can be undone. */}
      <div className="outfit-list">
        {outfits.map((o) => (
          <OutfitCard key={o.id} outfit={o} showDate onOpenItem={onOpenItem} onHighlight={onHighlight} />
        ))}
      </div>
    </>
  )
}
