import { useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { api } from '../api/index.js'
import { AVAILABILITY, AVAILABILITY_TONE as AVAIL_TONE, FORMALITY_LABELS, WARMTH_LABELS, categoryLabel, colorName } from '../lib/catalog.js'
import { formatDate, hostOf } from '../lib/format.js'
import { isHttpsUrl } from '../lib/validation.js'
import { Button } from '../ui/Button.jsx'
import { Card } from '../ui/Card.jsx'
import { Badge } from '../ui/Chip.jsx'
import { EmptyState } from '../ui/EmptyState.jsx'
import { ItemImage } from '../ui/GarmentArt.jsx'
import { Icon } from '../ui/Icon.jsx'
import { ConfirmDialog } from '../ui/Modal.jsx'
import { Segmented } from '../ui/Segmented.jsx'
import { PageLoader } from '../ui/Spinner.jsx'
import { Swatch } from '../ui/Swatch.jsx'
import { useToast } from '../ui/Toast.jsx'
import { TagForm } from './TagForm.jsx'

const SOURCE_LABEL = { manual: 'Added by hand', link: 'Imported from a link', photo: 'Tagged from a photo' }

function Meter({ label, value, labels }) {
  return (
    <div className="meter">
      <div className="meter__top">
        <span className="meter__label">{label}</span>
        <span className="meter__value">{labels[value - 1]}</span>
      </div>
      <div className="meter__track" role="meter" aria-label={label} aria-valuemin={1} aria-valuemax={5} aria-valuenow={value} aria-valuetext={labels[value - 1]}>
        {[1, 2, 3, 4, 5].map((n) => (
          <span key={n} className={`meter__dot ${n <= value ? 'is-on' : ''}`} />
        ))}
      </div>
    </div>
  )
}

export function ItemPage() {
  const { id } = useParams()
  const navigate = useNavigate()
  const toast = useToast()
  // Keyed by id so navigating between pieces shows the loader instead of stale data.
  const [data, setData] = useState({ id: null, item: null, error: null })
  const item = data.id === id ? data.item : null
  const error = data.id === id ? data.error : null
  const setItem = (next) => setData({ id, item: next, error: null })
  const [editing, setEditing] = useState(false)
  const [confirm, setConfirm] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const [availBusy, setAvailBusy] = useState(false)

  useEffect(() => {
    let live = true
    api.getItem(id).then(
      (i) => live && setData({ id, item: i, error: null }),
      (e) => live && setData({ id, item: null, error: e }),
    )
    return () => {
      live = false
    }
  }, [id])

  async function saveEdit(body) {
    const patch = { ...body }
    delete patch.image_key
    delete patch.tag_source
    const updated = await api.updateItem(id, patch)
    setItem(updated)
    setEditing(false)
    toast.success('Changes saved.')
  }

  async function changeAvailability(value) {
    setAvailBusy(true)
    try {
      setItem(await api.updateItem(id, { availability: value }))
    } catch (e) {
      toast.error(e)
    } finally {
      setAvailBusy(false)
    }
  }

  async function remove() {
    setDeleting(true)
    try {
      await api.deleteItem(id)
      toast.success(`${item.name} was removed.`)
      navigate('/closet', { replace: true })
    } catch (e) {
      toast.error(e)
      setDeleting(false)
      setConfirm(false)
    }
  }

  if (error) {
    return (
      <div className="container container--narrow">
        <EmptyState icon="search" title={error.code === 'not_found' ? 'Piece not found' : 'This piece didn’t load'} action={<Button to="/closet">Back to closet</Button>}>
          <p>{error.message}</p>
          {error.requestId && <p className="muted small">ref: {error.requestId}</p>}
        </EmptyState>
      </div>
    )
  }
  if (!item) return <PageLoader label="Loading piece" />

  return (
    <div className="container">
      <header className="page-head page-head--stack">
        <Button variant="ghost" size="sm" icon="chevronLeft" onClick={() => (editing ? setEditing(false) : navigate('/closet'))}>
          {editing ? 'Cancel edit' : 'Closet'}
        </Button>
      </header>

      {editing ? (
        <Card>
          <h1 className="page-title page-title--sm">Edit piece</h1>
          <TagForm initial={item} onSubmit={saveEdit} onError={toast.error} onCancel={() => setEditing(false)} submitLabel="Save changes" />
        </Card>
      ) : (
        <div className="detail">
          <div className="detail__media">
            <ItemImage item={item} eager />
          </div>
          <div className="detail__info">
            <p className="eyebrow">{categoryLabel(item.category)}{item.brand ? ` · ${item.brand}` : ''}</p>
            <h1 className="page-title">{item.name}</h1>
            <div className="detail__badges">
              <Badge tone={AVAIL_TONE[item.availability]}>{AVAILABILITY.find((a) => a.value === item.availability)?.label}</Badge>
              <Badge>
                <Icon name={item.tag_source === 'link' ? 'link' : item.tag_source === 'photo' ? 'camera' : 'edit'} size={14} />
                {SOURCE_LABEL[item.tag_source] || 'Added'}
              </Badge>
            </div>

            <Card className="detail__card">
              <div className="detail__section">
                <h2 className="detail__h">Colors</h2>
                <ul className="detail__colors">
                  {item.colors.map((c) => (
                    <li key={c}>
                      <Swatch hex={c} size="lg" />
                      <span>
                        {colorName(c)} <code className="muted">{c}</code>
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
              <div className="detail__section detail__meters">
                <Meter label="Warmth" value={item.warmth} labels={WARMTH_LABELS} />
                <Meter label="Formality" value={item.formality} labels={FORMALITY_LABELS} />
              </div>
              <div className="detail__section">
                <Segmented
                  label="Availability"
                  options={AVAILABILITY.map((a) => ({ value: a.value, label: a.label }))}
                  value={item.availability}
                  onChange={(v) => v !== item.availability && changeAvailability(v)}
                  disabled={availBusy}
                />
              </div>
              {isHttpsUrl(item.source_url) && (
                <div className="detail__section">
                  <h2 className="detail__h">Source</h2>
                  <a href={item.source_url} target="_blank" rel="noopener noreferrer" className="text-link">
                    {hostOf(item.source_url) || 'Product page'} <Icon name="external" size={14} />
                  </a>
                </div>
              )}
              <p className="muted small">Added {formatDate(item.created_at)}</p>
            </Card>

            <div className="detail__actions">
              <Button icon="edit" onClick={() => setEditing(true)}>
                Edit tags
              </Button>
              <Button variant="danger" icon="trash" onClick={() => setConfirm(true)}>
                Delete
              </Button>
            </div>
          </div>
        </div>
      )}

      <ConfirmDialog
        open={confirm}
        title="Delete this piece?"
        confirmLabel="Delete piece"
        busy={deleting}
        onConfirm={remove}
        onCancel={() => setConfirm(false)}
      >
        <p>
          <strong>{item.name}</strong> and its photo will be removed from your closet. Saved outfits that use it will
          show without it. This can’t be undone.
        </p>
      </ConfirmDialog>
    </div>
  )
}
