import { useId } from 'react'
import { Icon } from './Icon.jsx'

/** Label + control + hint/error, wired with aria-describedby. */
export function Field({ label, hint, error, required, optional, id: idProp, children, className = '', counter }) {
  const autoId = useId()
  const id = idProp || autoId
  const hintId = hint ? `${id}-hint` : undefined
  const errId = error ? `${id}-err` : undefined
  const describedBy = [hintId, errId].filter(Boolean).join(' ') || undefined
  return (
    <div className={`field ${error ? 'field--invalid' : ''} ${className}`}>
      {label && (
        <div className="field__top">
          <label className="field__label" htmlFor={id}>
            {label}
            {required && <span className="field__req" aria-hidden="true"> *</span>}
            {optional && <span className="field__opt"> (optional)</span>}
          </label>
          {counter}
        </div>
      )}
      {children({ id, 'aria-describedby': describedBy, 'aria-invalid': error ? true : undefined })}
      {hint && !error && (
        <p className="field__hint" id={hintId}>
          {hint}
        </p>
      )}
      {error && (
        <p className="field__error" id={errId}>
          <Icon name="alert" size={14} /> {error}
        </p>
      )}
    </div>
  )
}

export function Input({ label, hint, error, required, optional, className, id, counter, ...rest }) {
  return (
    <Field label={label} hint={hint} error={error} required={required} optional={optional} className={className} id={id} counter={counter}>
      {(a11y) => <input className="input" required={required} {...a11y} {...rest} />}
    </Field>
  )
}

export function Textarea({ label, hint, error, required, optional, className, id, maxLength, value, ...rest }) {
  const counter =
    maxLength && typeof value === 'string' ? (
      <span className="field__counter" aria-hidden="true">
        {value.length}/{maxLength}
      </span>
    ) : null
  return (
    <Field label={label} hint={hint} error={error} required={required} optional={optional} className={className} id={id} counter={counter}>
      {(a11y) => <textarea className="input textarea" maxLength={maxLength} value={value} {...a11y} {...rest} />}
    </Field>
  )
}

export function Select({ label, hint, error, required, optional, className, id, options, placeholder, ...rest }) {
  return (
    <Field label={label} hint={hint} error={error} required={required} optional={optional} className={className} id={id}>
      {(a11y) => (
        <div className="select">
          <select className="input select__control" required={required} {...a11y} {...rest}>
            {placeholder && (
              <option value="" disabled>
                {placeholder}
              </option>
            )}
            {options.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
          <Icon name="chevronDown" size={18} className="select__chevron" />
        </div>
      )}
    </Field>
  )
}
