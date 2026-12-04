// Live adapter: fetch against VITE_API_BASE_URL with the Cognito access token.
import { ApiError, errorFromResponse } from './errors.js'

export function createLiveApi({
  baseUrl,
  getToken,
  onUnauthorized = () => {},
  fetchImpl = (...a) => fetch(...a),
}) {
  async function request(method, path, { query, body } = {}) {
    const url = new URL(baseUrl + path)
    if (query) {
      for (const [k, v] of Object.entries(query)) {
        if (v !== undefined && v !== null && v !== '') url.searchParams.set(k, String(v))
      }
    }
    const token = await getToken()
    if (!token) {
      onUnauthorized()
      throw new ApiError({ status: 401, code: 'unauthorized' })
    }

    const headers = { Accept: 'application/json', Authorization: `Bearer ${token}` }
    if (body !== undefined) headers['Content-Type'] = 'application/json'

    let res
    try {
      res = await fetchImpl(url.toString(), {
        method,
        headers,
        body: body === undefined ? undefined : JSON.stringify(body),
      })
    } catch {
      throw new ApiError({ code: 'network' })
    }
    if (res.status === 401) onUnauthorized()
    if (!res.ok) throw await errorFromResponse(res)
    if (res.status === 204) return null
    return res.json()
  }

  return {
    mode: 'live',
    listItems: (filters = {}) =>
      request('GET', '/items', { query: { category: filters.category, availability: filters.availability } }).then(
        (r) => r.items,
      ),
    getItem: (id) => request('GET', `/items/${encodeURIComponent(id)}`),
    createItem: (body) => request('POST', '/items', { body }),
    updateItem: (id, patch) => request('PATCH', `/items/${encodeURIComponent(id)}`, { body: patch }),
    deleteItem: (id) => request('DELETE', `/items/${encodeURIComponent(id)}`),

    createUpload: (contentType) => request('POST', '/uploads', { body: { content_type: contentType } }),

    /** Presigned POST straight to S3: every policy field first, then the file. */
    async uploadToS3(upload, blob) {
      if (upload.max_bytes && blob.size > upload.max_bytes) {
        throw new ApiError({ code: 'upload_failed', message: 'That photo is too large even after resizing.' })
      }
      const form = new FormData()
      for (const [k, v] of Object.entries(upload.fields)) form.append(k, v)
      form.append('file', blob, 'photo.jpg')
      let res
      try {
        res = await fetchImpl(upload.url, { method: 'POST', body: form })
      } catch {
        throw new ApiError({ code: 'network' })
      }
      if (!res.ok) throw new ApiError({ status: res.status, code: 'upload_failed' })
    },

    tagUpload: (uploadId) => request('POST', `/uploads/${encodeURIComponent(uploadId)}/tags`, { body: {} }),
    importLink: (url, turnstileToken) =>
      request('POST', '/imports', { body: { url, turnstile_token: turnstileToken } }),

    getWeather: ({ lat, lon, city } = {}) =>
      request('GET', '/weather', { query: city ? { city } : { lat, lon } }),

    createOutfits: (body) => request('POST', '/outfits', { body }),
    listOutfits: ({ saved } = {}) =>
      request('GET', '/outfits', { query: saved ? { saved: 'true' } : undefined }).then((r) => r.outfits),
    updateOutfit: (id, patch) => request('PATCH', `/outfits/${encodeURIComponent(id)}`, { body: patch }),
    postEvent: (body) => request('POST', '/events', { body }),
  }
}
