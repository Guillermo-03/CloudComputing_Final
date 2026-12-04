import { useId, useRef } from 'react'

/**
 * Radio-group segmented control with arrow-key support.
 * options: [{ value, label, hint? }]
 */
export function Segmented({ label, options, value, onChange, size = 'md', error, describedBy, className = '', hideLabel = false, disabled = false }) {
  const id = useId()
  const refs = useRef([])
  const idx = options.findIndex((o) => o.value === value)

  function onKeyDown(e, i) {
    const dir = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key]
    if (!dir) return
    e.preventDefault()
    const next = (i + dir + options.length) % options.length
    onChange(options[next].value)
    refs.current[next]?.focus()
  }

  return (
    <div className={`segmented-wrap ${className}`}>
      {label && (
        <span className={hideLabel ? 'sr-only' : 'field__label'} id={`${id}-label`}>
          {label}
        </span>
      )}
      <div
        className={`segmented segmented--${size} ${error ? 'segmented--invalid' : ''}`}
        role="radiogroup"
        aria-labelledby={label ? `${id}-label` : undefined}
        aria-describedby={describedBy}
      >
        {options.map((o, i) => {
          const checked = o.value === value
          return (
            <button
              key={o.value}
              ref={(el) => (refs.current[i] = el)}
              type="button"
              role="radio"
              aria-checked={checked}
              tabIndex={checked || (idx === -1 && i === 0) ? 0 : -1}
              className={`segmented__opt ${checked ? 'is-checked' : ''}`}
              onClick={() => onChange(o.value)}
              onKeyDown={(e) => onKeyDown(e, i)}
              title={o.hint}
              disabled={disabled}
            >
              {o.label}
            </button>
          )
        })}
      </div>
    </div>
  )
}
