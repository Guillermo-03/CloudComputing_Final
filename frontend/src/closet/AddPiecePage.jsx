import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../api/index.js'
import { resizeToJpeg } from '../lib/image.js'
import { isHttpsUrl } from '../lib/validation.js'
import { Button } from '../ui/Button.jsx'
import { Card } from '../ui/Card.jsx'
import { Input } from '../ui/Field.jsx'
import { Icon } from '../ui/Icon.jsx'
import { Spinner } from '../ui/Spinner.jsx'
import { useToast } from '../ui/Toast.jsx'
import { Turnstile } from '../ui/Turnstile.jsx'
import { TagForm } from './TagForm.jsx'

const TABS = [
  { id: 'link', label: 'Paste a link', icon: 'link' },
  { id: 'photo', label: 'Use a photo', icon: 'camera' },
]

function Tabs({ tab, setTab }) {
  const refs = useRef({})
  const onKeyDown = (e) => {
    if (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft') return
    const next = tab === 'link' ? 'photo' : 'link'
    setTab(next)
    refs.current[next]?.focus()
  }
  return (
    <div className="tabs" role="tablist" aria-label="How to add the piece">
      {TABS.map((t) => (
        <button
          key={t.id}
          ref={(el) => (refs.current[t.id] = el)}
          type="button"
          role="tab"
          id={`tab-${t.id}`}
          aria-selected={tab === t.id}
          aria-controls={`panel-${t.id}`}
          tabIndex={tab === t.id ? 0 : -1}
          className={`tabs__tab ${tab === t.id ? 'is-active' : ''}`}
          onClick={() => setTab(t.id)}
          onKeyDown={onKeyDown}
        >
          <Icon name={t.icon} size={18} />
          {t.label}
        </button>
      ))}
    </div>
  )
}

function LinkTab({ onDraft, onUsePhoto }) {
  const toast = useToast()
  const turnstile = useRef(null)
  const [url, setUrl] = useState('')
  const [token, setToken] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const [blocked, setBlocked] = useState(null)

  async function submit(e) {
    e.preventDefault()
    const trimmed = url.trim()
    if (!isHttpsUrl(trimmed)) {
      setError('Paste a full product link that starts with https://')
      return
    }
    setError(null)
    setBlocked(null)
    setBusy(true)
    try {
      onDraft(await api.importLink(trimmed, token))
    } catch (err) {
      if (err.code === 'import_blocked' || err.code === 'not_a_product') setBlocked(err)
      else if (err.code === 'unsafe_url') setError(err.message)
      else toast.error(err)
      setBusy(false)
    } finally {
      turnstile.current?.reset() // tokens are single-use
    }
  }

  return (
    <form className="add-panel" onSubmit={submit} noValidate>
      <p className="add-panel__lead">Paste a product page from any store. We’ll read the details and suggest tags.</p>
      <Input
        label="Product link"
        type="url"
        inputMode="url"
        placeholder="https://store.example/product/linen-shirt"
        value={url}
        onChange={(e) => {
          setUrl(e.target.value)
          setError(null)
        }}
        error={error}
        hint="Tip: in mock mode, a link containing “blocked” shows the blocked-store state."
        disabled={busy}
        autoComplete="off"
      />
      <Turnstile ref={turnstile} onToken={setToken} action="import" />
      {blocked && (
        <div className="callout callout--warning" role="alert">
          <Icon name="alert" size={20} />
          <div>
            <p className="callout__title">{blocked.code === 'import_blocked' ? 'This store blocked the import' : 'No product found on that page'}</p>
            <p>{blocked.message}</p>
            {blocked.requestId && <p className="muted small">ref: {blocked.requestId}</p>}
            <Button size="sm" variant="secondary" icon="camera" onClick={onUsePhoto}>
              Add it with a photo
            </Button>
          </div>
        </div>
      )}
      <div className="form-actions form-actions--start">
        <Button type="submit" loading={busy} disabled={!token || !url.trim()} icon="sparkle">
          {busy ? 'Reading the page…' : 'Import piece'}
        </Button>
        {!token && !busy && <span className="muted small">Waiting for the human check…</span>}
      </div>
    </form>
  )
}

const STEPS = { resizing: 'Resizing on your device…', uploading: 'Uploading photo…', tagging: 'AI is tagging your piece…' }

function PhotoTab({ onDraft }) {
  const toast = useToast()
  const cameraRef = useRef(null)
  const libraryRef = useRef(null)
  const [step, setStep] = useState(null)
  const [preview, setPreview] = useState(null)

  useEffect(() => () => preview && URL.revokeObjectURL(preview), [preview])

  async function handleFile(file) {
    if (!file) return
    try {
      setStep('resizing')
      const blob = await resizeToJpeg(file)
      setPreview(URL.createObjectURL(blob))
      setStep('uploading')
      const upload = await api.createUpload('image/jpeg')
      await api.uploadToS3(upload, blob)
      setStep('tagging')
      onDraft(await api.tagUpload(upload.upload_id))
    } catch (err) {
      toast.error(err, 'That photo didn’t work. Try another one.')
      setStep(null)
    }
  }

  const onChange = (e) => {
    handleFile(e.target.files?.[0])
    e.target.value = ''
  }

  return (
    <div className="add-panel">
      <p className="add-panel__lead">
        Lay the piece flat or hang it up in good light. Photos are resized on your device and location data is removed
        before upload.
      </p>
      {step ? (
        <div className="photo-progress" role="status" aria-live="polite">
          {preview ? <img src={preview} alt="Your photo, resized" className="photo-progress__img" /> : <div className="photo-progress__img skeleton" />}
          <p className="photo-progress__step">
            <Spinner inline size={18} /> {STEPS[step]}
          </p>
        </div>
      ) : (
        <div className="photo-drop">
          <span className="photo-drop__icon" aria-hidden="true">
            <Icon name="camera" size={30} strokeWidth={1.5} />
          </span>
          <div className="photo-drop__buttons">
            <Button icon="camera" onClick={() => cameraRef.current?.click()}>
              Take a photo
            </Button>
            <Button variant="secondary" onClick={() => libraryRef.current?.click()}>
              Choose from library
            </Button>
          </div>
          <p className="muted small">JPEG, PNG or WebP. Resized to 1024 px.</p>
          <input ref={cameraRef} type="file" accept="image/*" capture="environment" className="sr-only" tabIndex={-1} aria-label="Take a photo" onChange={onChange} />
          <input ref={libraryRef} type="file" accept="image/jpeg,image/png,image/webp,image/*" className="sr-only" tabIndex={-1} aria-label="Choose a photo" onChange={onChange} />
        </div>
      )}
    </div>
  )
}

export function AddPiecePage() {
  const navigate = useNavigate()
  const toast = useToast()
  const [tab, setTab] = useState('link')
  const [draft, setDraft] = useState(null)

  async function save(body) {
    const item = await api.createItem(body)
    toast.success(`${item.name} added to your closet.`)
    navigate('/closet')
  }

  return (
    <div className="container container--narrow">
      <header className="page-head page-head--stack">
        <Button variant="ghost" size="sm" icon="chevronLeft" onClick={() => (draft ? setDraft(null) : navigate('/closet'))}>
          {draft ? 'Start over' : 'Closet'}
        </Button>
        <div>
          <p className="eyebrow">{draft ? 'Step 2 of 2' : 'Step 1 of 2'}</p>
          <h1 className="page-title">{draft ? 'Review the details' : 'Add a piece'}</h1>
        </div>
      </header>

      {draft ? (
        <Card>
          <TagForm
            initial={draft}
            extra={{ image_key: draft.image_key || null, tag_source: draft.tag_source || 'manual' }}
            onSubmit={save}
            onError={toast.error}
            onCancel={() => setDraft(null)}
            submitLabel="Save to closet"
          />
        </Card>
      ) : (
        <Card className="add-card">
          <Tabs tab={tab} setTab={setTab} />
          <div role="tabpanel" id={`panel-${tab}`} aria-labelledby={`tab-${tab}`}>
            {tab === 'link' ? <LinkTab onDraft={setDraft} onUsePhoto={() => setTab('photo')} /> : <PhotoTab onDraft={setDraft} />}
          </div>
          <p className="add-card__manual">
            No link or photo?{' '}
            <button type="button" className="link-btn" onClick={() => setDraft({ tag_source: 'manual' })}>
              Enter the details by hand
            </button>
          </p>
        </Card>
      )}
    </div>
  )
}

