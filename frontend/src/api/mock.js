// Mock adapter: same interface and shapes as the live API (docs/api.md), backed by
// memory and persisted to localStorage so changes survive a reload.
import { uuid } from '../lib/format.js'
import { normalizeItem, validateItem, isHttpsUrl } from '../lib/validation.js'
import { ApiError, friendlyMessage } from './errors.js'
import { seedItems } from './seed.js'

const STATE_KEY = 'aicloset.mock.v1'
const PHOTOS_KEY = 'aicloset.mock.photos'
const MOCK_SUB = 'mock-user'
const WRITABLE = [
  'name', 'category', 'colors', 'warmth', 'formality', 'brand',
  'source_url', 'image_key', 'availability', 'tag_source',
]

const clone = (v) => (v === undefined ? v : JSON.parse(JSON.stringify(v)))
const nowIso = () => new Date().toISOString()

function fail(status, code, extra = {}) {
  throw new ApiError({
    status,
    code,
    message: friendlyMessage(code, extra.message),
    requestId: `mock-${uuid().slice(0, 8)}`,
    fields: extra.fields ?? null,
  })
}

// ---------- weather ----------
const COLD_CITIES = [
  'chicago', 'boston', 'new york', 'toronto', 'montreal', 'minneapolis', 'denver', 'oslo',
  'stockholm', 'helsinki', 'moscow', 'berlin', 'london', 'seattle', 'anchorage', 'reykjavik',
]

export function mockWeather({ city, lat } = {}) {
  const name = city ? city.trim() : 'Your location'
  const key = name.toLowerCase()
  const cold = city ? COLD_CITIES.some((c) => key.includes(c)) || key.includes('cold') : Number(lat) > 45
  const location = city ? name.replace(/\b\w/g, (ch) => ch.toUpperCase()) : name
  return cold
    ? { location, temp_c: 4.6, feels_like_c: 1.2, precip_probability: 20, wind_kph: 22.0,
        summary: '5°C (feels 1°C), clear and cold, breezy' }
    : { location, temp_c: 21.4, feels_like_c: 21.0, precip_probability: 5, wind_kph: 8.0,
        summary: '21°C (feels 21°C), sunny' }
}

// ---------- import drafts ----------
const KEYWORDS = [
  [/jean|pant|trouser|chino|short|skirt|legging|jogger/, 'bottom'],
  [/dress|gown|jumpsuit/, 'dress'],
  [/jacket|coat|parka|blazer|puffer|trench|cardigan|anorak/, 'outerwear'],
  [/sneaker|shoe|boot|loafer|sandal|heel|trainer|oxford-shoe/, 'shoes'],
  [/hat|cap|beanie|scarf|belt|bag|tote|watch|glove|sunglass/, 'accessory'],
]
const COLOR_WORDS = {
  black: '#111111', white: '#ffffff', cream: '#f3ead8', ivory: '#f3ead8', grey: '#8a8d91',
  gray: '#8a8d91', navy: '#1f2a44', blue: '#3b5b8c', denim: '#2b3a55', beige: '#c8b28e',
  khaki: '#c8b28e', brown: '#8b5a2b', tan: '#b98a5a', camel: '#b98a5a', red: '#b22234',
  pink: '#e8a0a8', green: '#2f6b4f', olive: '#4b5d3a', yellow: '#e3b23c', mustard: '#e3b23c',
  purple: '#6b4c8a', rust: '#a2412a', orange: '#d9682b',
}
const DEFAULTS = {
  top: { warmth: 2, formality: 2, color: '#f3ead8' },
  bottom: { warmth: 3, formality: 2, color: '#2b3a55' },
  dress: { warmth: 2, formality: 3, color: '#111111' },
  outerwear: { warmth: 4, formality: 3, color: '#b98a5a' },
  shoes: { warmth: 2, formality: 2, color: '#ffffff' },
  accessory: { warmth: 2, formality: 2, color: '#8b5a2b' },
}

export function draftFromUrl(rawUrl) {
  const url = new URL(rawUrl)
  const host = url.hostname.replace(/^www\./, '')
  const brandWord = host.split('.')[0] || 'Store'
  const brand = brandWord.charAt(0).toUpperCase() + brandWord.slice(1)
  const slug = decodeURIComponent(url.pathname)
    .split('/')
    .filter(Boolean)
    .map((s) => s.replace(/\.(html?|aspx?)$/i, ''))
    .filter((s) => /[a-z]{3,}/i.test(s) && !/^(p|product|products|item|shop|en|us|en-us)$/i.test(s))
    .pop() || ''
  const words = slug.toLowerCase().split(/[-_+\s]+/).filter((w) => w && !/^\d+$/.test(w))
  const text = words.join('-')
  const category = KEYWORDS.find(([re]) => re.test(text))?.[1] ?? 'top'
  const colors = [...new Set(words.map((w) => COLOR_WORDS[w]).filter(Boolean))].slice(0, 5)
  const d = DEFAULTS[category]
  const name = words.length
    ? words.join(' ').replace(/^\w/, (c) => c.toUpperCase()).slice(0, 80)
    : `${brand} ${category === 'shoes' ? 'shoes' : category}`
  return {
    name,
    category,
    colors: colors.length ? colors : [d.color],
    warmth: /wool|knit|fleece|puffer|down|cashmere/.test(text) ? 4 : d.warmth,
    formality: /blazer|suit|silk|oxford|loafer/.test(text) ? 4 : d.formality,
    brand,
    source_url: rawUrl,
    image_key: null,
    image_url: null,
    tag_source: 'link',
  }
}

const PHOTO_DRAFTS = [
  { name: 'Cream cable-knit sweater', category: 'top', colors: ['#f3ead8'], warmth: 4, formality: 2 },
  { name: 'Dark wash straight jeans', category: 'bottom', colors: ['#2b3a55'], warmth: 3, formality: 2 },
  { name: 'Olive utility jacket', category: 'outerwear', colors: ['#4b5d3a'], warmth: 3, formality: 2 },
  { name: 'Striped cotton shirt', category: 'top', colors: ['#ffffff', '#6b8cae'], warmth: 2, formality: 3 },
]

// ---------- outfits ----------
const OCCASION_FORMALITY = { work: 4, dinner: 4, date: 3, casual: 2, outdoors: 1, workout: 1 }

function targetWarmth(feels) {
  if (feels < 5) return 5
  if (feels < 12) return 4
  if (feels < 18) return 3
  if (feels < 24) return 2
  return 1
}

export function buildOutfits(items, weather, { occasion } = {}) {
  const avail = items.filter((i) => i.availability === 'available')
  const by = (cat) => avail.filter((i) => i.category === cat)
  const tw = targetWarmth(weather.feels_like_c)
  const tf = OCCASION_FORMALITY[occasion] ?? 2
  const score = (i) => Math.abs(i.warmth - tw) * 1.2 + Math.abs(i.formality - tf)
  const rank = (list) => [...list].sort((a, b) => score(a) - score(b))
  const tops = rank(by('top'))
  const bottoms = rank(by('bottom'))
  const dresses = rank(by('dress'))
  const shoes = rank(by('shoes'))
  const outer = rank(by('outerwear'))
  const acc = rank(by('accessory'))
  const needsLayer = weather.feels_like_c < 14 || weather.precip_probability >= 50

  const combos = []
  const seen = new Set()
  const add = (pieces) => {
    const key = pieces.map((p) => p.id).sort().join()
    if (!seen.has(key)) {
      seen.add(key)
      combos.push(pieces)
    }
  }
  if (shoes.length) {
    for (let n = 0; n < 3; n++) {
      if (n === 1 && dresses.length) add([dresses[0], shoes[n % shoes.length]])
      if (tops.length && bottoms.length) {
        add([tops[n % tops.length], bottoms[(n + (n > 1 ? 1 : 0)) % bottoms.length], shoes[n % shoes.length]])
      }
      if (n === 2 && dresses.length > 1) add([dresses[1], shoes[(n + 1) % shoes.length]])
    }
  }
  return combos.slice(0, 3).map((base, n) => {
    const pieces = [...base]
    if (needsLayer && outer.length) pieces.push(outer[n % outer.length])
    if (acc.length && (tw >= 4 || tf >= 4) && n !== 1) pieces.push(acc[n % acc.length])
    return pieces
  })
}

function reasonFor(pieces, weather, occasion, fallback) {
  const names = pieces.map((p) => p.name.toLowerCase())
  const list = names.length > 1 ? `${names.slice(0, -1).join(', ')} and ${names.at(-1)}` : names[0]
  const t = Math.round(weather.feels_like_c)
  if (fallback) return `Matched by warmth for a ${t}°C day: ${list}.`
  const layer = pieces.find((p) => p.category === 'outerwear')
  const opener = occasion ? `For ${occasion === 'work' ? 'a work day' : `a ${occasion}`}` : 'For today'
  const tail = layer
    ? `The ${layer.name.toLowerCase()} keeps you comfortable at ${t}°C.`
    : `Light enough for ${t}°C without overheating.`
  return `${opener}: ${list.charAt(0).toUpperCase() + list.slice(1)}. ${tail}`
}

// ---------- adapter ----------
export function createMockApi({ latency = [250, 550], storage = localStorage, random = Math.random } = {}) {
  let state = load()
  const photos = loadPhotos()

  function load() {
    try {
      const saved = JSON.parse(storage.getItem(STATE_KEY))
      if (saved?.items) return { items: saved.items, outfits: saved.outfits || [], events: saved.events || [] }
    } catch {
      /* corrupt state: reseed */
    }
    return { items: seedItems(), outfits: [], events: [] }
  }
  function loadPhotos() {
    try {
      return JSON.parse(storage.getItem(PHOTOS_KEY)) || {}
    } catch {
      return {}
    }
  }
  function persist() {
    try {
      storage.setItem(STATE_KEY, JSON.stringify(state))
    } catch {
      /* storage full: keep in memory */
    }
  }
  function persistPhotos() {
    try {
      storage.setItem(PHOTOS_KEY, JSON.stringify(photos))
    } catch {
      /* photos too large for storage: they last until reload */
    }
  }

  const delay = () => {
    const [min, max] = Array.isArray(latency) ? latency : [latency, latency]
    const ms = min + random() * (max - min)
    return ms > 0 ? new Promise((r) => setTimeout(r, ms)) : Promise.resolve()
  }
  const withUrl = (item) => ({ ...clone(item), image_url: item.image_key ? photos[item.image_key] || null : null })
  const findItem = (id) => state.items.find((i) => i.id === id)
  const expand = (o) => ({
    ...clone(o),
    items: o.item_ids.map(findItem).filter(Boolean).map(withUrl),
  })

  function checkBody(body, partial) {
    const fields = validateItem(body, { partial })
    if (body.image_key && !String(body.image_key).startsWith(`uploads/${MOCK_SUB}/`)) {
      fields.image_key = 'Must be one of your uploads.'
    }
    if (Object.keys(fields).length) fail(400, 'validation_failed', { message: 'Some fields are invalid.', fields })
  }
  const pick = (body) => Object.fromEntries(Object.entries(body).filter(([k]) => WRITABLE.includes(k)))

  return {
    mode: 'mock',

    async listItems({ category, availability } = {}) {
      await delay()
      return state.items
        .filter((i) => (!category || i.category === category) && (!availability || i.availability === availability))
        .sort((a, b) => b.created_at.localeCompare(a.created_at))
        .map(withUrl)
    },

    async getItem(id) {
      await delay()
      const item = findItem(id)
      if (!item) fail(404, 'not_found')
      return withUrl(item)
    },

    async createItem(body) {
      await delay()
      const clean = normalizeItem(pick(body))
      checkBody(clean, false)
      const t = nowIso()
      const item = {
        id: uuid(), brand: null, source_url: null, image_key: null, availability: 'available',
        tag_source: 'manual', ...clean, image_url: null, created_at: t, updated_at: t,
      }
      state.items.push(item)
      persist()
      return withUrl(item)
    },

    async updateItem(id, patch) {
      await delay()
      const item = findItem(id)
      if (!item) fail(404, 'not_found')
      const clean = normalizeItem(pick(patch))
      checkBody(clean, true)
      Object.assign(item, clean, { updated_at: nowIso() })
      persist()
      return withUrl(item)
    },

    async deleteItem(id) {
      await delay()
      const item = findItem(id)
      if (!item) fail(404, 'not_found')
      state.items = state.items.filter((i) => i.id !== id)
      if (item.image_key) {
        delete photos[item.image_key]
        persistPhotos()
      }
      persist()
      return null
    },

    async createUpload(contentType) {
      await delay()
      if (!['image/jpeg', 'image/png', 'image/webp'].includes(contentType)) {
        fail(400, 'validation_failed', { fields: { content_type: 'Use a JPEG, PNG or WebP image.' } })
      }
      const id = uuid()
      const ext = { 'image/jpeg': 'jpg', 'image/png': 'png', 'image/webp': 'webp' }[contentType]
      const key = `uploads/${MOCK_SUB}/${id}.${ext}`
      return {
        upload_id: id, key, url: 'mock://s3/',
        fields: { key, 'Content-Type': contentType, policy: 'mock', 'x-amz-signature': 'mock' },
        max_bytes: 5242880, expires_in: 300,
      }
    },

    async uploadToS3(upload, blob) {
      if (blob.size > upload.max_bytes) fail(400, 'upload_failed', { message: 'That photo is too large.' })
      const dataUrl = await new Promise((resolve, reject) => {
        const r = new FileReader()
        r.onload = () => resolve(r.result)
        r.onerror = () => reject(new ApiError({ code: 'upload_failed' }))
        r.readAsDataURL(blob)
      })
      photos[upload.key] = dataUrl
      persistPhotos()
      await delay()
    },

    async tagUpload(uploadId) {
      await delay()
      await delay()
      const key = Object.keys(photos).find((k) => k.includes(uploadId))
      if (!key) fail(404, 'not_found')
      const d = PHOTO_DRAFTS[Math.floor(random() * PHOTO_DRAFTS.length)]
      return { ...clone(d), brand: null, source_url: null, image_key: key, image_url: photos[key], tag_source: 'photo' }
    },

    async importLink(url, turnstileToken) {
      await delay()
      await delay()
      if (!turnstileToken) fail(400, 'turnstile_failed')
      if (!isHttpsUrl(url)) fail(400, 'unsafe_url')
      if (url.toLowerCase().includes('blocked')) {
        fail(422, 'import_blocked', {
          message: 'This store blocked the import. Add the piece with a photo instead.',
        })
      }
      return draftFromUrl(url)
    },

    async getWeather({ lat, lon, city } = {}) {
      await delay()
      if (city !== undefined && city !== null) {
        const c = String(city).trim()
        if (!c || !/[a-z]/i.test(c) || c.toLowerCase().includes('nowhere')) fail(404, 'not_found', { message: 'We couldn’t find that city.' })
        return mockWeather({ city: c })
      }
      if (!Number.isFinite(Number(lat)) || !Number.isFinite(Number(lon))) {
        fail(400, 'validation_failed', { fields: { lat: 'Give lat and lon, or city.' } })
      }
      return mockWeather({ lat })
    },

    async createOutfits(body = {}) {
      await delay()
      await delay()
      if (!body.turnstile_token) fail(400, 'turnstile_failed')
      const fields = {}
      if (body.occasion && String(body.occasion).length > 40) fields.occasion = 'Up to 40 characters.'
      if (body.note && String(body.note).length > 200) fields.note = 'Up to 200 characters.'
      if (!body.city && (body.lat == null || body.lon == null)) fields.city = 'Give lat and lon, or city.'
      if (Object.keys(fields).length) fail(400, 'validation_failed', { message: 'Some fields are invalid.', fields })

      const weather = body.city ? mockWeather({ city: body.city }) : mockWeather({ lat: body.lat })
      const fallback = random() < 0.3
      const requestId = uuid()
      const t = nowIso()
      const combos = buildOutfits(state.items, weather, { occasion: body.occasion })
      const outfits = combos.map((pieces, n) => ({
        id: uuid(),
        request_id: requestId,
        position: n + 1,
        item_ids: pieces.map((p) => p.id),
        reason: reasonFor(pieces, weather, body.occasion, fallback),
        saved: false,
        created_at: t,
      }))
      state.outfits.push(...outfits)
      persist()
      return { request_id: requestId, weather, fallback_used: fallback, outfits: outfits.map(expand) }
    },

    async listOutfits({ saved } = {}) {
      await delay()
      return state.outfits
        .filter((o) => !saved || o.saved)
        .sort((a, b) => b.created_at.localeCompare(a.created_at) || a.position - b.position)
        .map(expand)
    },

    async updateOutfit(id, patch = {}) {
      await delay()
      const o = state.outfits.find((x) => x.id === id)
      if (!o) fail(404, 'not_found')
      if (typeof patch.saved !== 'boolean') fail(400, 'validation_failed', { fields: { saved: 'Must be true or false.' } })
      o.saved = patch.saved
      persist()
      return expand(o)
    },

    async postEvent(body = {}) {
      await delay()
      const fields = {}
      if (!body.client_event_id) fields.client_event_id = 'Required.'
      if (!['save', 'unsave', 'reject', 'wore'].includes(body.type)) fields.type = 'Unknown event type.'
      if (body.reason && (body.type !== 'reject' || String(body.reason).length > 200)) {
        fields.reason = 'Only for reject, up to 200 characters.'
      }
      if (Object.keys(fields).length) fail(400, 'validation_failed', { message: 'Some fields are invalid.', fields })
      const dup = state.events.find((e) => e.client_event_id === body.client_event_id)
      if (dup) return { id: dup.id, duplicate: true }
      const o = state.outfits.find((x) => x.id === body.outfit_id)
      if (!o) fail(404, 'not_found')
      const ev = { id: uuid(), client_event_id: body.client_event_id, type: body.type, outfit_id: o.id,
        reason: body.reason ?? null, created_at: nowIso() }
      state.events.push(ev)
      if (body.type === 'save') o.saved = true
      if (body.type === 'unsave') o.saved = false
      persist()
      return { id: ev.id, duplicate: false }
    },

    /** Test/dev helper: inspect recorded events. */
    _events: () => clone(state.events),
  }
}

