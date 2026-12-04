import { colorName, isLight } from '../lib/catalog.js'
import { Icon } from './Icon.jsx'

export function Swatch({ hex, size = 'md', selected, onClick, label, className = '' }) {
  const name = label || colorName(hex)
  const style = { '--swatch': hex }
  const cls = `swatch swatch--${size} ${isLight(hex) ? 'swatch--light' : ''} ${selected ? 'swatch--selected' : ''} ${className}`
  if (!onClick) {
    return <span className={cls} style={style} title={`${name} ${hex}`} role="img" aria-label={`${name} (${hex})`} />
  }
  return (
    <button type="button" className={cls} style={style} onClick={onClick} aria-pressed={!!selected} aria-label={name} title={`${name} ${hex}`}>
      {selected && <Icon name="check" size={size === 'lg' ? 18 : 14} strokeWidth={2.6} />}
    </button>
  )
}
