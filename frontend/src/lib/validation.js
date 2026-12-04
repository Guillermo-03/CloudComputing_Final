// Client-side item validation. Mirrors the field rules in docs/api.md so users see
// errors before a round trip; the server stays the source of truth.
import { AVAILABILITY_VALUES, CATEGORY_VALUES, TAG_SOURCES } from './catalog.js'

export const HEX_RE = /^#[0-9a-f]{6}$/

export const LIMITS = { name: 80, brand: 60, sourceUrl: 2048, minColors: 1, maxColors: 5 }

const isInt1to5 = (v) => Number.isInteger(v) && v >= 1 && v <= 5

export function isHttpsUrl(value) {
  try {
    const u = new URL(value)
    return u.protocol === 'https:' && Boolean(u.hostname)
  } catch {
    return false
  }
}

/** Turns raw form values into an API body: trims strings, empties to null, lowercases hex. */
export function normalizeItem(values) {
  const out = {}
  if ('name' in values) out.name = String(values.name ?? '').trim()
  if ('category' in values) out.category = values.category
  if ('colors' in values) out.colors = (values.colors ?? []).map((c) => String(c).toLowerCase())
  if ('warmth' in values) out.warmth = Number(values.warmth)
  if ('formality' in values) out.formality = Number(values.formality)
  if ('brand' in values) out.brand = String(values.brand ?? '').trim() || null
  if ('source_url' in values) out.source_url = String(values.source_url ?? '').trim() || null
  if ('image_key' in values) out.image_key = values.image_key || null
  if ('availability' in values) out.availability = values.availability
  if ('tag_source' in values) out.tag_source = values.tag_source
  return out
}

/**
 * Returns a { field: message } map; empty means valid.
 * With partial=true (PATCH), only the fields present are checked.
 */
export function validateItem(body, { partial = false } = {}) {
  const errors = {}
  const has = (k) => k in body && body[k] !== undefined
  const need = (k) => !partial || has(k)

  if (need('name')) {
    const name = typeof body.name === 'string' ? body.name.trim() : ''
    if (!name) errors.name = 'Give this piece a name.'
    else if (name.length > LIMITS.name) errors.name = `Keep the name under ${LIMITS.name} characters.`
  }
  if (need('category') && !CATEGORY_VALUES.includes(body.category)) {
    errors.category = 'Pick a category.'
  }
  if (need('colors')) {
    const colors = body.colors
    if (!Array.isArray(colors) || colors.length < LIMITS.minColors) {
      errors.colors = 'Pick at least one color.'
    } else if (colors.length > LIMITS.maxColors) {
      errors.colors = `Pick up to ${LIMITS.maxColors} colors.`
    } else if (!colors.every((c) => typeof c === 'string' && HEX_RE.test(c))) {
      errors.colors = 'Colors must be hex values like #1f2a44.'
    }
  }
  if (need('warmth') && !isInt1to5(body.warmth)) errors.warmth = 'Must be an integer from 1 to 5.'
  if (need('formality') && !isInt1to5(body.formality)) {
    errors.formality = 'Must be an integer from 1 to 5.'
  }
  if (has('brand') && body.brand !== null) {
    if (typeof body.brand !== 'string' || body.brand.length > LIMITS.brand) {
      errors.brand = `Keep the brand under ${LIMITS.brand} characters.`
    }
  }
  if (has('source_url') && body.source_url !== null) {
    if (typeof body.source_url !== 'string' || body.source_url.length > LIMITS.sourceUrl) {
      errors.source_url = 'That link is too long.'
    } else if (!isHttpsUrl(body.source_url)) {
      errors.source_url = 'Use a full https:// link.'
    }
  }
  if (has('availability') && !AVAILABILITY_VALUES.includes(body.availability)) {
    errors.availability = 'Unknown availability.'
  }
  if (has('tag_source') && !TAG_SOURCES.includes(body.tag_source)) {
    errors.tag_source = 'Unknown tag source.'
  }
  return errors
}
