import { useState } from 'react'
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
import { useCloset } from './ClosetStore.jsx'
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

/**
 * Item details panel. Reads the piece from the shared closet store, so edits,
 * availability changes and deletes show in the grid at once.
 */
export function ItemPanel({ itemId, onDeleted, onModeChange }) {
  const toast = useToast()
  const closet = useCloset()
  const item = closet.items?.find((i) => i.id === itemId) || null
  const [editing, setEditingState] = useState(false)
  const setEditing = (v) => {
    setEditingState(v)
    onModeChange?.(v)
  }
  const [confirm, setConfirm] = useState(false)
  const [deleting, setDeleting] = useState(false)

  async function saveEdit(body) {
    const patch = { ...body }
    delete patch.image_key
    delete patch.tag_source
    const updated = await api.updateItem(itemId, patch)
    closet.replace(updated)
    setEditing(false)
    toast.success('Changes saved.')
  }

  async function remove() {
    setDeleting(true)
    try {
      await api.deleteItem(itemId)
      toast.success(`${item.name} was removed.`)
      setConfirm(false)
      closet.remove(itemId)
      onDeleted?.(itemId)
    } catch (e) {
      toast.error(e)
      setDeleting(false)
      setConfirm(false)
    }
  }

  if (closet.error && !closet.items) {
    return (
      <EmptyState icon="alert" tone="error" title="This piece didn’t load">
        <p>{closet.error.message}</p>
        {closet.error.requestId && <p className="muted small">ref: {closet.error.requestId}</p>}
      </EmptyState>
    )
  }
  if (!closet.items) return <PageLoader label="Loading piece" />
  if (!item) {
    return (
      <EmptyState icon="search" title="Piece not found">
        <p>It may have been removed from your closet.</p>
      </EmptyState>
    )
  }

  if (editing) {
    return (
      <Card>
        <div className="step-head">
          <h3 className="card-title">Edit tags</h3>
          <Button variant="ghost" size="sm" onClick={() => setEditing(false)}>
            Cancel edit
          </Button>
        </div>
        <TagForm initial={item} onSubmit={saveEdit} onError={toast.error} onCancel={() => setEditing(false)} submitLabel="Save changes" />
      </Card>
    )
  }

  return (
    <div className="detail">
      <div className="detail__media">
        <ItemImage item={item} eager />
      </div>
      <div className="detail__info">
        <p className="eyebrow">
          {categoryLabel(item.category)}
          {item.brand ? ` · ${item.brand}` : ''}
        </p>
        <h3 className="detail__name">{item.name}</h3>
        <div className="detail__badges">
          <Badge tone={AVAIL_TONE[item.availability]}>{AVAILABILITY.find((a) => a.value === item.availability)?.label}</Badge>
          <Badge>
            <Icon name={item.tag_source === 'link' ? 'link' : item.tag_source === 'photo' ? 'camera' : 'edit'} size={14} />
            {SOURCE_LABEL[item.tag_source] || 'Added'}
          </Badge>
        </div>
      </div>

      <Card className="detail__card">
        <div className="detail__section">
          <h4 className="detail__h">Colors</h4>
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
            onChange={(v) => closet.setAvailability(item, v)}
            disabled={closet.pending[item.id]}
          />
        </div>
        {isHttpsUrl(item.source_url) && (
          <div className="detail__section">
            <h4 className="detail__h">Source</h4>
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
