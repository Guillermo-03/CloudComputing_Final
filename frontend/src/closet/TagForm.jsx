import { useId, useState } from 'react'
import { CATEGORIES, FORMALITY_LABELS, PRESET_COLORS, WARMTH_LABELS, colorName } from '../lib/catalog.js'
import { LIMITS, normalizeItem, validateItem } from '../lib/validation.js'
import { Button } from '../ui/Button.jsx'
import { ItemImage } from '../ui/GarmentArt.jsx'
import { Icon } from '../ui/Icon.jsx'
import { Input, Select } from '../ui/Field.jsx'
import { Segmented } from '../ui/Segmented.jsx'
import { Swatch } from '../ui/Swatch.jsx'

const EMPTY = {
  name: '',
  category: '',
  colors: [],
  warmth: 3,
  formality: 2,
  brand: '',
  source_url: '',
}

function toForm(draft = {}) {
  return {
    ...EMPTY,
    ...Object.fromEntries(Object.entries(draft).filter(([k, v]) => k in EMPTY && v !== null && v !== undefined)),
    colors: [...(draft.colors || [])],
  }
}

const scale = (labels) => labels.map((label, i) => ({ value: i + 1, label: String(i + 1), hint: label }))

/**
 * Shared review form for link drafts, photo drafts and edits.
 * onSubmit(body) receives an API-ready body. If it throws, server `fields` errors are shown
 * inline and onError(err) is called (e.g. to show a toast).
 */
export function TagForm({ initial, onSubmit, onError, onCancel, submitLabel = 'Save piece', extra = {}, previewImage = true }) {
  const [values, setValues] = useState(() => toForm(initial))
  const [errors, setErrors] = useState({})
  const [busy, setBusy] = useState(false)
  const [custom, setCustom] = useState('#6b8cae')
  const colorsHelpId = useId()

  const set = (k, v) => {
    setValues((s) => ({ ...s, [k]: v }))
    if (errors[k]) setErrors((e) => ({ ...e, [k]: undefined }))
  }

  function toggleColor(hex) {
    const has = values.colors.includes(hex)
    if (!has && values.colors.length >= LIMITS.maxColors) {
      setErrors((e) => ({ ...e, colors: `Pick up to ${LIMITS.maxColors} colors.` }))
      return
    }
    set('colors', has ? values.colors.filter((c) => c !== hex) : [...values.colors, hex])
  }

  async function handleSubmit(e) {
    e.preventDefault()
    const body = { ...normalizeItem(values), ...extra }
    const found = validateItem(body)
    setErrors(found)
    if (Object.keys(found).length) {
      const first = Object.keys(found)[0]
      document.querySelector(`[data-field="${first}"] input, [data-field="${first}"] select, [data-field="${first}"] button`)?.focus()
      return
    }
    setBusy(true)
    try {
      await onSubmit(body)
    } catch (err) {
      if (err?.fields) setErrors(err.fields)
      setBusy(false)
      onError?.(err)
    }
  }

  const customHex = custom.toLowerCase()
  const extraColors = values.colors.filter((c) => !PRESET_COLORS.some((p) => p.hex === c))
  const previewItem = { ...initial, ...values, colors: values.colors.length ? values.colors : ['#c8b28e'], category: values.category || 'top' }

  return (
    <form className="tag-form" onSubmit={handleSubmit} noValidate>
      {previewImage && (
        <div className="tag-form__preview">
          <ItemImage item={previewItem} eager />
          {initial?.tag_source && initial.tag_source !== 'manual' && (
            <p className="tag-form__ai">
              <Icon name="sparkle" size={16} /> AI suggested these tags. Check them before saving.
            </p>
          )}
        </div>
      )}

      <div className="tag-form__fields">
        <div data-field="name">
          <Input
            label="Name"
            required
            value={values.name}
            maxLength={LIMITS.name}
            onChange={(e) => set('name', e.target.value)}
            error={errors.name}
            placeholder="e.g. Grey crewneck sweater"
            autoComplete="off"
          />
        </div>

        <div data-field="category">
          <Select
            label="Category"
            required
            value={values.category}
            onChange={(e) => set('category', e.target.value)}
            options={CATEGORIES.map((c) => ({ value: c.value, label: c.single }))}
            placeholder="Choose a category"
            error={errors.category}
          />
        </div>

        <fieldset className="field fieldset" data-field="colors" aria-describedby={colorsHelpId}>
          <legend className="field__label">
            Colors <span className="field__req" aria-hidden="true">*</span>
            <span className="field__counter">{values.colors.length}/{LIMITS.maxColors}</span>
          </legend>
          <div className="swatch-grid">
            {PRESET_COLORS.map((c) => (
              <Swatch key={c.hex} hex={c.hex} label={c.name} selected={values.colors.includes(c.hex)} onClick={() => toggleColor(c.hex)} />
            ))}
            {extraColors.map((hex) => (
              <Swatch key={hex} hex={hex} label={`Custom ${hex}`} selected onClick={() => toggleColor(hex)} />
            ))}
          </div>
          <div className="custom-color">
            <label className="custom-color__picker">
              <span className="sr-only">Custom color</span>
              <input type="color" value={custom} onChange={(e) => setCustom(e.target.value)} />
            </label>
            <code className="custom-color__hex">{customHex}</code>
            <Button size="sm" variant="secondary" icon="plus" onClick={() => !values.colors.includes(customHex) && toggleColor(customHex)}>
              Add color
            </Button>
          </div>
          {values.colors.length > 0 && (
            <ul className="color-list" aria-label="Selected colors">
              {values.colors.map((hex) => (
                <li key={hex} className="color-list__item">
                  <Swatch hex={hex} size="xs" />
                  <span>{colorName(hex)}</span>
                  <button type="button" className="color-list__remove" onClick={() => toggleColor(hex)} aria-label={`Remove ${colorName(hex)}`}>
                    <Icon name="x" size={14} />
                  </button>
                </li>
              ))}
            </ul>
          )}
          {errors.colors ? (
            <p className="field__error" id={colorsHelpId}>
              <Icon name="alert" size={14} /> {errors.colors}
            </p>
          ) : (
            <p className="field__hint" id={colorsHelpId}>
              Pick 1 to 5 colors, main color first.
            </p>
          )}
        </fieldset>

        <div className="tag-form__row" data-field="warmth">
          <Segmented label="Warmth" options={scale(WARMTH_LABELS)} value={values.warmth} onChange={(v) => set('warmth', v)} error={errors.warmth} />
          <p className={errors.warmth ? 'field__error' : 'field__hint'}>{errors.warmth || WARMTH_LABELS[values.warmth - 1]}</p>
        </div>

        <div className="tag-form__row" data-field="formality">
          <Segmented label="Formality" options={scale(FORMALITY_LABELS)} value={values.formality} onChange={(v) => set('formality', v)} error={errors.formality} />
          <p className={errors.formality ? 'field__error' : 'field__hint'}>{errors.formality || FORMALITY_LABELS[values.formality - 1]}</p>
        </div>

        <div className="tag-form__pair">
          <div data-field="brand">
            <Input label="Brand" optional value={values.brand} maxLength={LIMITS.brand} onChange={(e) => set('brand', e.target.value)} error={errors.brand} autoComplete="off" />
          </div>
          <div data-field="source_url">
            <Input
              label="Source link"
              optional
              type="url"
              inputMode="url"
              value={values.source_url}
              onChange={(e) => set('source_url', e.target.value)}
              error={errors.source_url}
              placeholder="https://"
            />
          </div>
        </div>

        <div className="form-actions">
          {onCancel && (
            <Button variant="ghost" onClick={onCancel} disabled={busy}>
              Cancel
            </Button>
          )}
          <Button type="submit" loading={busy} icon="check">
            {submitLabel}
          </Button>
        </div>
      </div>
    </form>
  )
}
