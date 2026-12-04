import { describe, expect, it, vi } from 'vitest'
import { ApiError } from './errors.js'
import { createLiveApi } from './live.js'
import { createMockApi } from './mock.js'

const json = (status, body, headers = {}) => ({
  ok: status >= 200 && status < 300,
  status,
  headers: new Headers(headers),
  json: async () => body,
})

describe('live adapter', () => {
  it('sends the bearer token and JSON body', async () => {
    const fetchImpl = vi.fn(async () => json(201, { id: '1' }))
    const api = createLiveApi({ baseUrl: 'https://api.test', getToken: async () => 'TOKEN', fetchImpl })
    await api.createItem({ name: 'x' })
    const [url, init] = fetchImpl.mock.calls[0]
    expect(url).toBe('https://api.test/items')
    expect(init.method).toBe('POST')
    expect(init.headers.Authorization).toBe('Bearer TOKEN')
    expect(JSON.parse(init.body)).toEqual({ name: 'x' })
  })

  it('reports an expired session when there is no token or the API answers 401', async () => {
    const onUnauthorized = vi.fn()
    const noToken = createLiveApi({ baseUrl: 'https://api.test', getToken: async () => null, onUnauthorized, fetchImpl: vi.fn() })
    await expect(noToken.listItems()).rejects.toBeInstanceOf(ApiError)
    const rejected = createLiveApi({
      baseUrl: 'https://api.test',
      getToken: async () => 't',
      onUnauthorized,
      fetchImpl: vi.fn(async () => json(401, { message: 'Unauthorized' })),
    })
    await expect(rejected.listItems()).rejects.toBeInstanceOf(ApiError)
    expect(onUnauthorized).toHaveBeenCalledTimes(2)
  })

  it('maps the error shape to an ApiError with a friendly message and request ID', async () => {
    const fetchImpl = vi.fn(async () =>
      json(400, { error: { code: 'validation_failed', message: 'Some fields are invalid.', request_id: 'req-42', fields: { warmth: 'Bad' } } }),
    )
    const api = createLiveApi({ baseUrl: 'https://api.test', getToken: async () => 't', fetchImpl })
    const err = await api.createItem({}).catch((e) => e)
    expect(err).toBeInstanceOf(ApiError)
    expect(err.code).toBe('validation_failed')
    expect(err.requestId).toBe('req-42')
    expect(err.fields).toEqual({ warmth: 'Bad' })
  })

  it('falls back to the X-Request-Id header and a status-based code', async () => {
    const fetchImpl = vi.fn(async () => ({ ok: false, status: 429, headers: new Headers({ 'X-Request-Id': 'hdr-1' }), json: async () => { throw new Error('no body') } }))
    const api = createLiveApi({ baseUrl: 'https://api.test', getToken: async () => 't', fetchImpl })
    const err = await api.listItems().catch((e) => e)
    expect(err.code).toBe('rate_limited')
    expect(err.requestId).toBe('hdr-1')
    expect(err.message).toMatch(/moment/)
  })

  it('posts S3 policy fields before the file', async () => {
    const fetchImpl = vi.fn(async () => ({ ok: true, status: 204 }))
    const api = createLiveApi({ baseUrl: 'https://api.test', getToken: async () => 't', fetchImpl })
    const upload = { url: 'https://bucket.s3.amazonaws.com/', fields: { key: 'uploads/s/1.jpg', 'Content-Type': 'image/jpeg', policy: 'p' }, max_bytes: 100 }
    await api.uploadToS3(upload, new Blob(['abc'], { type: 'image/jpeg' }))
    const form = fetchImpl.mock.calls[0][1].body
    expect([...form.keys()]).toEqual(['key', 'Content-Type', 'policy', 'file'])
    expect(fetchImpl.mock.calls[0][1].headers).toBeUndefined() // browser sets the multipart boundary
  })

  it('uses the weather query by city or coordinates', async () => {
    const fetchImpl = vi.fn(async () => json(200, {}))
    const api = createLiveApi({ baseUrl: 'https://api.test', getToken: async () => 't', fetchImpl })
    await api.getWeather({ city: 'Oslo' })
    await api.getWeather({ lat: 1.5, lon: 2 })
    await api.listOutfits({ saved: true })
    expect(fetchImpl.mock.calls.map((c) => c[0])).toEqual([
      'https://api.test/weather?city=Oslo',
      'https://api.test/weather?lat=1.5&lon=2',
      'https://api.test/outfits?saved=true',
    ])
  })
})

describe('mock adapter', () => {
  const make = () => createMockApi({ latency: 0 })

  it('seeds about 20 pieces across every category', async () => {
    const items = await make().listItems()
    expect(items.length).toBeGreaterThanOrEqual(18)
    expect(new Set(items.map((i) => i.category))).toEqual(new Set(['top', 'bottom', 'dress', 'outerwear', 'shoes', 'accessory']))
  })

  it('persists changes across a reload', async () => {
    const a = make()
    const created = await a.createItem({ name: 'Test tee', category: 'top', colors: ['#111111'], warmth: 1, formality: 1 })
    const b = make()
    expect((await b.getItem(created.id)).name).toBe('Test tee')
  })

  it('rejects invalid items with validation_failed fields', async () => {
    const err = await make().createItem({ name: '', category: 'top', colors: [], warmth: 1, formality: 1 }).catch((e) => e)
    expect(err.code).toBe('validation_failed')
    expect(err.fields).toHaveProperty('name')
    expect(err.fields).toHaveProperty('colors')
  })

  it('returns a draft for an import link, and 422 import_blocked for a blocked store', async () => {
    const api = make()
    const draft = await api.importLink('https://www.uniqlo.com/us/en/products/navy-wool-blazer-123', 'tok')
    expect(draft).toMatchObject({ category: 'outerwear', brand: 'Uniqlo', tag_source: 'link', colors: ['#1f2a44'] })
    const err = await api.importLink('https://blocked.example/item', 'tok').catch((e) => e)
    expect(err.status).toBe(422)
    expect(err.code).toBe('import_blocked')
  })

  it('builds valid outfits only from available pieces, with outerwear when cold', async () => {
    const api = make()
    const res = await api.createOutfits({ city: 'Chicago', turnstile_token: 't' })
    expect(res.outfits.length).toBeGreaterThan(0)
    for (const o of res.outfits) {
      const cats = o.items.map((i) => i.category)
      const ok = (cats.includes('top') && cats.includes('bottom') && cats.includes('shoes')) || (cats.includes('dress') && cats.includes('shoes'))
      expect(ok).toBe(true)
      expect(cats).toContain('outerwear')
      expect(o.items.every((i) => i.availability === 'available')).toBe(true)
      expect(o.reason).toBeTruthy()
    }
  })

  it('deduplicates events by client_event_id and updates saved', async () => {
    const api = make()
    const { outfits } = await api.createOutfits({ city: 'Miami', turnstile_token: 't' })
    const body = { client_event_id: 'e-1', type: 'save', outfit_id: outfits[0].id, reason: null }
    expect((await api.postEvent(body)).duplicate).toBe(false)
    expect((await api.postEvent(body)).duplicate).toBe(true)
    const saved = await make().listOutfits({ saved: true })
    expect(saved.map((o) => o.id)).toEqual([outfits[0].id])
  })
})
