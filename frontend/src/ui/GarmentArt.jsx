import { useId, useState } from 'react'
import { categoryLabel } from '../lib/catalog.js'

// Generated placeholder for pieces without a photo: a garment silhouette per category,
// filled with the item's own colors (multi-color pieces get stripes).
const SHAPES = {
  top: {
    body: 'M36 16 L23 20 L9 36 L19 46 L27 40 L27 88 L73 88 L73 40 L81 46 L91 36 L77 20 L64 16 C61 22 56 25 50 25 C44 25 39 22 36 16 Z',
    details: ['M36 16 C39 22 44 25 50 25 C56 25 61 22 64 16'],
  },
  bottom: {
    body: 'M30 10 L70 10 L75 90 L56 90 L50 38 L44 90 L25 90 Z',
    details: ['M30 18 L70 18', 'M50 18 L50 34', 'M36 18 C36 26 40 28 44 28'],
  },
  dress: {
    body: 'M40 8 L44 8 C45 15 55 15 56 8 L60 8 L62 30 C62 34 61 36 58 38 L77 90 L23 90 L42 38 C39 36 38 34 38 30 Z',
    details: ['M42 38 C47 40 53 40 58 38'],
  },
  outerwear: {
    body: 'M37 10 L21 16 L11 40 L13 82 L23 82 L25 48 L26 92 L74 92 L75 48 L77 82 L87 82 L89 40 L79 16 L63 10 L50 30 Z',
    details: ['M50 30 L50 92', 'M37 10 L44 38 L50 30', 'M63 10 L56 38 L50 30', 'M30 64 L40 64', 'M60 64 L70 64'],
    buttons: [[54, 50], [54, 62], [54, 74]],
  },
  shoes: {
    body: 'M8 64 C8 54 12 46 18 44 L33 42 C39 48 47 50 56 48 L70 56 C80 60 90 62 92 70 L92 75 L8 75 Z',
    sole: 'M6 75 L94 75 L94 80 C94 82.5 92 84 90 84 L10 84 C8 84 6 82.5 6 80 Z',
    details: ['M40 52 L46 47', 'M46 54 L52 49', 'M52 56 L58 51'],
  },
  accessory: {
    body: 'M20 40 L80 40 L86 88 L14 88 Z',
    handle: 'M36 40 C36 18 64 18 64 40',
    details: ['M20 50 L80 50'],
  },
}

export function GarmentArt({ category, colors = [], className = '', title }) {
  const raw = useId()
  const id = `g${raw.replace(/[^a-zA-Z0-9]/g, '')}`
  const shape = SHAPES[category] || SHAPES.top
  const palette = colors.length ? colors : ['#c8b28e']
  const multi = palette.length > 1 && category !== 'shoes'
  const fill = multi ? `url(#${id})` : palette[0]
  const band = 100 / (palette.length * 3)
  const label = title || `${categoryLabel(category)} illustration`

  return (
    <svg className={`garment-art ${className}`} viewBox="0 0 100 100" role="img" aria-label={label} preserveAspectRatio="xMidYMid meet">
      {multi && (
        <defs>
          <pattern id={id} width="100" height={band * palette.length} patternUnits="userSpaceOnUse">
            {palette.map((c, i) => (
              <rect key={c + i} x="0" y={i * band} width="100" height={band} fill={c} />
            ))}
          </pattern>
        </defs>
      )}
      <ellipse cx="50" cy="94" rx="34" ry="3.2" className="garment-art__shadow" />
      {shape.handle && <path d={shape.handle} fill="none" stroke={palette.at(-1)} strokeWidth="5" strokeLinecap="round" />}
      <path d={shape.body} fill={fill} className="garment-art__body" />
      {shape.sole && <path d={shape.sole} fill={palette[1] || '#f4efe8'} className="garment-art__body" />}
      {shape.details.map((d) => (
        <path key={d} d={d} fill="none" className="garment-art__line" />
      ))}
      {shape.buttons?.map(([cx, cy]) => <circle key={cy} cx={cx} cy={cy} r="1.8" className="garment-art__button" />)}
      <path d={shape.body} fill="url(#garment-sheen)" className="garment-art__sheen" />
    </svg>
  )
}

/** Shared SVG defs (one per page) for a soft highlight over every garment. */
export function GarmentDefs() {
  return (
    <svg width="0" height="0" style={{ position: 'absolute' }} aria-hidden="true" focusable="false">
      <defs>
        <linearGradient id="garment-sheen" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#fff" stopOpacity="0.22" />
          <stop offset="0.55" stopColor="#fff" stopOpacity="0" />
          <stop offset="1" stopColor="#000" stopOpacity="0.12" />
        </linearGradient>
      </defs>
    </svg>
  )
}

/** Photo when there is one (lazy-loaded), generated art otherwise or if the photo fails. */
export function ItemImage({ item, className = '', eager = false, sizes }) {
  const [failed, setFailed] = useState(false)
  if (item?.image_url && !failed) {
    return (
      <img
        className={`item-image ${className}`}
        src={item.image_url}
        alt={item.name}
        loading={eager ? 'eager' : 'lazy'}
        decoding="async"
        sizes={sizes}
        onError={() => setFailed(true)}
      />
    )
  }
  return (
    <div className={`item-image item-image--art ${className}`}>
      <GarmentArt category={item?.category} colors={item?.colors} title={item?.name} />
    </div>
  )
}
