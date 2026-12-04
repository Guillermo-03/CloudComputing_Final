import { useRef, useState } from 'react'
import { api } from '../api/index.js'
import { categoryLabel } from '../lib/catalog.js'
import { formatDate, uuid } from '../lib/format.js'
import { Button } from '../ui/Button.jsx'
import { Badge } from '../ui/Chip.jsx'
import { Textarea } from '../ui/Field.jsx'
import { ItemImage } from '../ui/GarmentArt.jsx'
import { Icon } from '../ui/Icon.jsx'
import { Modal } from '../ui/Modal.jsx'
import { useToast } from '../ui/Toast.jsx'

const ORDER = ['outerwear', 'top', 'dress', 'bottom', 'shoes', 'accessory']

/**
 * One outfit with feedback actions. Each action posts one event with a fresh
 * client_event_id; a synchronous ref guard plus disabled buttons stop double submits.
 *
 * onOpenItem(item) opens a piece; onHighlight(ids | null) fires while the card is
 * hovered or focused so the closet grid can light up its pieces.
 */
export function OutfitCard({
  outfit,
  fallback = false,
  onSavedChange,
  onStatusChange,
  initialStatus = null,
  onOpenItem,
  onHighlight,
  showDate = false,
  client = api,
}) {
  const toast = useToast()
  const [saved, setSaved] = useState(Boolean(outfit.saved))
  const [pending, setPending] = useState(null)
  const [status, setStatusState] = useState(initialStatus) // 'rejected' | 'wore'
  const [rejectOpen, setRejectOpen] = useState(false)
  const [reason, setReason] = useState('')
  const inFlight = useRef(false)
  // One idempotency key per action, kept until the server confirms it, so a retry
  // after a lost response is deduplicated by client_event_id.
  const eventIds = useRef({})

  const setStatus = (next) => {
    setStatusState(next)
    onStatusChange?.(outfit, next)
  }
  const ids = (outfit.items || []).map((i) => i.id)
  const highlight = () => onHighlight?.(ids)
  const unhighlight = (e) => {
    if (e?.type === 'blur' && e.currentTarget.contains(e.relatedTarget)) return
    onHighlight?.(null)
  }

  const items = [...(outfit.items || [])].sort((a, b) => ORDER.indexOf(a.category) - ORDER.indexOf(b.category))

  async function send(type, extra = {}) {
    if (inFlight.current) return false
    inFlight.current = true
    setPending(type)
    try {
      const id = (eventIds.current[type] ??= uuid())
      await client.postEvent({ client_event_id: id, type, outfit_id: outfit.id, reason: null, ...extra })
      delete eventIds.current[type]
      return true
    } catch (e) {
      toast.error(e)
      return false
    } finally {
      inFlight.current = false
      setPending(null)
    }
  }

  async function toggleSave() {
    const next = !saved
    if (await send(next ? 'save' : 'unsave')) {
      setSaved(next)
      onSavedChange?.(outfit, next)
      toast.success(next ? 'Outfit saved.' : 'Removed from saved.')
    }
  }

  async function wore() {
    if (await send('wore')) {
      setStatus('wore')
      toast.success('Logged. Nice choice!')
    }
  }

  async function reject(e) {
    e.preventDefault()
    const r = reason.trim()
    if (await send('reject', { reason: r || null })) {
      setStatus('rejected')
      setRejectOpen(false)
      toast.info('Thanks, we’ll suggest differently next time.')
    }
  }

  const busy = pending !== null

  return (
    <article
      className={`outfit ${status === 'rejected' ? 'outfit--rejected' : ''}`}
      aria-label={`Outfit ${outfit.position}`}
      onMouseEnter={highlight}
      onMouseLeave={unhighlight}
      onFocus={highlight}
      onBlur={unhighlight}
    >
      <header className="outfit__head">
        <span className="outfit__num">Look {outfit.position}</span>
        <div className="outfit__tags">
          {fallback && (
            <Badge tone="warning">
              <Icon name="info" size={14} /> Backup pick
            </Badge>
          )}
          {status === 'wore' && <Badge tone="success"><Icon name="check" size={14} /> Worn</Badge>}
          {status === 'rejected' && <Badge>Not for me</Badge>}
          {showDate && <span className="muted small">{formatDate(outfit.created_at)}</span>}
        </div>
      </header>

      <ul className={`outfit__items outfit__items--${Math.min(items.length, 5)}`}>
        {items.map((item) => (
          <li key={item.id} className="outfit__item">
            <button type="button" className="outfit__thumb" title={item.name} aria-label={`Open ${item.name}`} onClick={() => onOpenItem?.(item)}>
              <ItemImage item={item} />
            </button>
            <span className="outfit__item-name">{item.name}</span>
            <span className="outfit__item-cat">{categoryLabel(item.category)}</span>
          </li>
        ))}
        {items.length === 0 && <li className="muted small">The pieces in this outfit were removed.</li>}
      </ul>

      <p className="outfit__reason">
        <Icon name="sparkle" size={16} className="outfit__reason-icon" />
        <span>{outfit.reason}</span>
      </p>
      {fallback && <p className="outfit__fallback muted small">Our stylist AI was unavailable, so this look was matched by warmth.</p>}

      <footer className="outfit__actions">
        <Button
          variant={saved ? 'ink' : 'secondary'}
          size="sm"
          icon="bookmark"
          onClick={toggleSave}
          loading={pending === 'save' || pending === 'unsave'}
          disabled={busy}
          aria-pressed={saved}
        >
          {saved ? 'Saved' : 'Save'}
        </Button>
        <Button variant="secondary" size="sm" icon="check" onClick={wore} loading={pending === 'wore'} disabled={busy || status === 'wore'}>
          {status === 'wore' ? 'Worn today' : 'I wore this'}
        </Button>
        <Button variant="ghost" size="sm" icon="thumbDown" onClick={() => setRejectOpen(true)} disabled={busy || status === 'rejected'}>
          Not for me
        </Button>
      </footer>

      <Modal
        open={rejectOpen}
        onClose={() => pending !== 'reject' && setRejectOpen(false)}
        title="What didn’t work?"
        size="sm"
        footer={
          <>
            <Button variant="ghost" onClick={() => setRejectOpen(false)} disabled={pending === 'reject'}>
              Cancel
            </Button>
            <Button type="submit" form={`reject-${outfit.id}`} loading={pending === 'reject'}>
              Send feedback
            </Button>
          </>
        }
      >
        <form id={`reject-${outfit.id}`} onSubmit={reject}>
          <Textarea
            label="Reason"
            optional
            rows={3}
            maxLength={200}
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            placeholder="e.g. Too warm for today, colors clash…"
          />
        </form>
      </Modal>
    </article>
  )
}
