import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../api/index.js'
import { OCCASIONS } from '../lib/catalog.js'
import { Button } from '../ui/Button.jsx'
import { Card } from '../ui/Card.jsx'
import { Chip } from '../ui/Chip.jsx'
import { EmptyState } from '../ui/EmptyState.jsx'
import { Input, Textarea } from '../ui/Field.jsx'
import { Icon } from '../ui/Icon.jsx'
import { Spinner } from '../ui/Spinner.jsx'
import { useToast } from '../ui/Toast.jsx'
import { Turnstile } from '../ui/Turnstile.jsx'
import { OutfitCard } from './OutfitCard.jsx'
import { WeatherCard, WeatherSkeleton } from './WeatherCard.jsx'

const LOC_KEY = 'aicloset.lastCity'

function LocationPicker({ status, onLocate, onCity, initialCity = '' }) {
  const [city, setCity] = useState(initialCity)
  const [error, setError] = useState(null)
  const canGeo = typeof navigator !== 'undefined' && 'geolocation' in navigator
  const inputRef = useRef(null)

  useEffect(() => {
    if (status === 'denied') inputRef.current?.focus()
  }, [status])

  return (
    <Card className="locate">
      <div className="locate__head">
        <span className="locate__icon" aria-hidden="true">
          <Icon name="pin" size={22} />
        </span>
        <div>
          <h2 className="card-title">Where are you today?</h2>
          <p className="muted">We use your location only to look up the weather.</p>
        </div>
      </div>
      {status === 'denied' && (
        <p className="callout callout--info" role="status">
          <Icon name="info" size={18} /> Location is off for this site. Search for your city instead.
        </p>
      )}
      {canGeo && status !== 'denied' && (
        <Button icon="pin" onClick={onLocate} loading={status === 'locating'} block>
          {status === 'locating' ? 'Finding you…' : 'Use my location'}
        </Button>
      )}
      {canGeo && status !== 'denied' && <div className="divider"><span>or</span></div>}
      <form
        className="locate__form"
        onSubmit={(e) => {
          e.preventDefault()
          const c = city.trim()
          if (c.length < 2) return setError('Type a city name.')
          setError(null)
          onCity(c)
        }}
        role="search"
      >
        <Input
          ref={inputRef}
          label="City"
          placeholder="e.g. San Francisco"
          value={city}
          onChange={(e) => setCity(e.target.value)}
          error={error}
          autoComplete="address-level2"
          enterKeyHint="search"
        />
        <Button type="submit" variant="secondary" icon="search">
          Search
        </Button>
      </form>
    </Card>
  )
}

export function TodayPage() {
  const toast = useToast()
  const turnstile = useRef(null)
  const [lastCity] = useState(() => localStorage.getItem(LOC_KEY))
  const [loc, setLoc] = useState(() => (lastCity ? { city: lastCity } : null)) // { lat, lon } | { city }
  const [locStatus, setLocStatus] = useState('idle') // idle | locating | denied
  const [picking, setPicking] = useState(!lastCity)
  const [weather, setWeather] = useState(null)
  const [weatherError, setWeatherError] = useState(null)
  const [occasion, setOccasion] = useState('')
  const [note, setNote] = useState('')
  const [token, setToken] = useState(null)
  const [generating, setGenerating] = useState(false)
  const [result, setResult] = useState(null)
  const [genError, setGenError] = useState(null)

  const chooseLocation = useCallback((where) => {
    setLoc(where)
    setPicking(false)
    setWeather(null)
    setWeatherError(null)
  }, [])

  // Fetch the weather whenever the location changes.
  useEffect(() => {
    if (!loc) return undefined
    let live = true
    api.getWeather(loc).then(
      (w) => {
        if (!live) return
        setWeather(w)
        if (loc.city) localStorage.setItem(LOC_KEY, loc.city)
      },
      (e) => {
        if (!live) return
        setWeatherError(e)
        setPicking(true)
      },
    )
    return () => {
      live = false
    }
  }, [loc])

  const locate = useCallback(() => {
    if (!navigator.geolocation) return setLocStatus('denied')
    setLocStatus('locating')
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setLocStatus('idle')
        chooseLocation({ lat: +pos.coords.latitude.toFixed(3), lon: +pos.coords.longitude.toFixed(3) })
      },
      () => setLocStatus('denied'),
      { enableHighAccuracy: false, timeout: 10000, maximumAge: 15 * 60 * 1000 },
    )
  }, [chooseLocation])

  // If location access was already granted, use it right away; if it was blocked,
  // go straight to city search.
  useEffect(() => {
    let cancelled = false
    navigator.permissions
      ?.query?.({ name: 'geolocation' })
      .then((p) => {
        if (cancelled) return
        if (p.state === 'granted') locate()
        else if (p.state === 'denied') setLocStatus('denied')
      })
      .catch(() => {})
    return () => {
      cancelled = true
    }
  }, [locate])

  async function generate() {
    if (!token || !loc) return
    setGenerating(true)
    setGenError(null)
    try {
      const body = {
        lat: loc.lat ?? null,
        lon: loc.lon ?? null,
        city: loc.city ?? null,
        occasion: occasion || null,
        note: note.trim() || null,
        turnstile_token: token,
      }
      const r = await api.createOutfits(body)
      setResult(r)
      setWeather(r.weather)
      requestAnimationFrame(() => document.getElementById('results')?.scrollIntoView?.({ behavior: 'smooth', block: 'start' }))
    } catch (e) {
      setGenError(e)
      toast.error(e)
    } finally {
      setGenerating(false)
      turnstile.current?.reset() // single-use token: get a fresh one for the next try
    }
  }

  return (
    <div className="container">
      <header className="page-head">
        <div>
          <p className="eyebrow">{new Date().toLocaleDateString(undefined, { weekday: 'long', month: 'long', day: 'numeric' })}</p>
          <h1 className="page-title">What to wear today</h1>
          <p className="page-sub">Outfits from your available pieces, matched to the weather.</p>
        </div>
      </header>

      <div className="today">
        <div className="today__setup">
          {picking || !loc ? (
            <>
              {weatherError && (
                <p className="callout callout--error" role="alert">
                  <Icon name="alert" size={18} /> {weatherError.message}
                  {weatherError.requestId && <span className="muted small"> ref: {weatherError.requestId}</span>}
                </p>
              )}
              <LocationPicker status={locStatus} onLocate={locate} onCity={(city) => chooseLocation({ city })} initialCity={loc?.city || ''} />
            </>
          ) : weather ? (
            <WeatherCard weather={weather} onChangeLocation={() => setPicking(true)} />
          ) : (
            <WeatherSkeleton />
          )}

          <Card className="prefs">
            <h2 className="card-title">Plans for today</h2>
            <div className="chip-row chip-row--wrap" role="group" aria-label="Occasion (optional)">
              {OCCASIONS.map((o) => (
                <Chip key={o} selected={occasion === o} onClick={() => setOccasion(occasion === o ? '' : o)}>
                  {o.charAt(0).toUpperCase() + o.slice(1)}
                </Chip>
              ))}
            </div>
            <Textarea
              label="Anything else?"
              optional
              rows={2}
              maxLength={200}
              value={note}
              onChange={(e) => setNote(e.target.value)}
              placeholder="e.g. a bit dressy, lots of walking"
            />
            <Turnstile ref={turnstile} onToken={setToken} action="outfits" />
            <Button size="lg" block icon="sparkle" onClick={generate} loading={generating} disabled={!token || !loc || !weather}>
              {generating ? 'Styling your looks…' : result ? 'Generate new looks' : 'Generate outfits'}
            </Button>
            {!loc ? (
              <p className="muted small center">Set your location first.</p>
            ) : !token && !generating ? (
              <p className="muted small center">Waiting for the human check…</p>
            ) : null}
          </Card>
        </div>

        <section className="today__results" id="results" aria-live="polite" aria-busy={generating}>
          {generating ? (
            <div className="results-loading">
              <Spinner size={28} label="Generating outfits" />
              <p>Picking pieces from your closet…</p>
            </div>
          ) : genError && !result ? (
            <EmptyState icon="alert" tone="error" title="No outfits this time">
              <p>{genError.message}</p>
              {genError.requestId && <p className="muted small">ref: {genError.requestId}</p>}
            </EmptyState>
          ) : result ? (
            result.outfits.length === 0 ? (
              <EmptyState title="Not enough to make an outfit" action={<Button to="/closet/add" icon="plus">Add a piece</Button>}>
                <p>
                  Outfits need a top, bottom and shoes, or a dress and shoes, that are marked available. Check your
                  closet for pieces in the laundry.
                </p>
              </EmptyState>
            ) : (
              <>
                <h2 className="section-title">
                  {result.outfits.length} {result.outfits.length === 1 ? 'look' : 'looks'} for today
                </h2>
                <div className="outfit-list">
                  {result.outfits.map((o) => (
                    <OutfitCard key={o.id} outfit={o} fallback={result.fallback_used} />
                  ))}
                </div>
              </>
            )
          ) : (
            <div className="results-empty">
              <Icon name="sparkle" size={28} strokeWidth={1.4} />
              <p>Your looks will appear here.</p>
            </div>
          )}
        </section>
      </div>
    </div>
  )
}
