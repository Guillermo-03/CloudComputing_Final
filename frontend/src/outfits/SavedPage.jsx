import { useCallback, useEffect, useState } from 'react'
import { api } from '../api/index.js'
import { Button } from '../ui/Button.jsx'
import { EmptyState } from '../ui/EmptyState.jsx'
import { PageLoader } from '../ui/Spinner.jsx'
import { OutfitCard } from './OutfitCard.jsx'

export function SavedPage() {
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

  return (
    <div className="container">
      <header className="page-head">
        <div>
          <p className="eyebrow">Saved</p>
          <h1 className="page-title">Looks you loved</h1>
          {outfits && outfits.length > 0 && <p className="page-sub">{outfits.length} saved {outfits.length === 1 ? 'outfit' : 'outfits'}</p>}
        </div>
      </header>
      {error ? (
        <EmptyState icon="alert" tone="error" title="Saved outfits didn’t load" action={<Button variant="secondary" icon="refresh" onClick={retry}>Try again</Button>}>
          <p>{error.message}</p>
          {error.requestId && <p className="muted small">ref: {error.requestId}</p>}
        </EmptyState>
      ) : !outfits ? (
        <PageLoader label="Loading saved outfits" />
      ) : outfits.length === 0 ? (
        <EmptyState icon="bookmark" title="No saved outfits yet" action={<Button to="/today" icon="sparkle">Build today’s outfit</Button>}>
          <p>Tap Save on a look you like and it will wait for you here.</p>
        </EmptyState>
      ) : (
        // Unsaving keeps the card on screen until the next visit, so a mis-tap can be undone.
        <div className="outfit-list outfit-list--grid">
          {outfits.map((o) => (
            <OutfitCard key={o.id} outfit={o} showDate />
          ))}
        </div>
      )}
    </div>
  )
}
