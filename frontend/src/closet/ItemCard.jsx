import { Link } from 'react-router-dom'
import { AVAILABILITY, AVAILABILITY_TONE as AVAIL_TONE, categoryLabel } from '../lib/catalog.js'
import { ItemImage } from '../ui/GarmentArt.jsx'
import { Segmented } from '../ui/Segmented.jsx'
import { Swatch } from '../ui/Swatch.jsx'

export function ItemCard({ item, onAvailability, pending }) {
  return (
    <article className={`item-card item-card--${item.availability}`}>
      <Link to={`/items/${item.id}`} className="item-card__link">
        <div className="item-card__media">
          <ItemImage item={item} />
          {item.availability !== 'available' && (
            <span className={`item-card__status badge badge--${AVAIL_TONE[item.availability]}`}>
              {item.availability === 'laundry' ? 'In laundry' : 'Unavailable'}
            </span>
          )}
        </div>
        <div className="item-card__body">
          <h3 className="item-card__name">{item.name}</h3>
          <p className="item-card__meta">
            <span>{item.brand || categoryLabel(item.category)}</span>
            <span className="item-card__swatches" aria-hidden="true">
              {item.colors.slice(0, 3).map((c) => (
                <Swatch key={c} hex={c} size="xs" />
              ))}
            </span>
          </p>
        </div>
      </Link>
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
