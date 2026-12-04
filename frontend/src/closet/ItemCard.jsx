import { AVAILABILITY, AVAILABILITY_TONE as AVAIL_TONE, categoryLabel } from '../lib/catalog.js'
import { ItemImage } from '../ui/GarmentArt.jsx'
import { Segmented } from '../ui/Segmented.jsx'
import { Swatch } from '../ui/Swatch.jsx'

export function ItemCard({ item, onAvailability, onSelect, pending, selected = false, highlighted = false }) {
  const cls = ['item-card', `item-card--${item.availability}`, selected && 'is-selected', highlighted && 'is-highlighted']
    .filter(Boolean)
    .join(' ')
  return (
    <article className={cls} data-item-id={item.id}>
      <button type="button" className="item-card__link" onClick={() => onSelect?.(item)} aria-current={selected ? 'true' : undefined}>
        <span className="item-card__media">
          <ItemImage item={item} />
          {item.availability !== 'available' && (
            <span className={`item-card__status badge badge--${AVAIL_TONE[item.availability]}`}>
              {item.availability === 'laundry' ? 'In laundry' : 'Unavailable'}
            </span>
          )}
        </span>
        <span className="item-card__body">
          <span className="item-card__name">{item.name}</span>
          <span className="item-card__meta">
            <span>{item.brand || categoryLabel(item.category)}</span>
            <span className="item-card__swatches" aria-hidden="true">
              {item.colors.slice(0, 3).map((c) => (
                <Swatch key={c} hex={c} size="xs" />
              ))}
            </span>
          </span>
        </span>
      </button>
      <div className="item-card__foot">
        <Segmented
          label={`Availability of ${item.name}`}
          hideLabel
          size="xs"
          options={AVAILABILITY.map((a) => ({ value: a.value, label: a.short, hint: a.label }))}
          value={item.availability}
          onChange={(v) => v !== item.availability && onAvailability(item, v)}
          disabled={pending}
        />
      </div>
    </article>
  )
}

export function ItemCardSkeleton() {
  return (
    <div className="item-card item-card--skeleton" aria-hidden="true">
      <div className="item-card__media skeleton" />
      <div className="item-card__body">
        <div className="skeleton skeleton--line" />
        <div className="skeleton skeleton--line skeleton--short" />
      </div>
    </div>
  )
}
