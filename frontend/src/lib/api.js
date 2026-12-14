// Small fetch wrapper: JWT auth with automatic refresh, X-Cafe tenant header, friendly errors.
// The cafe slug header is only a *selection*; the backend validates membership on every request.

const ACCESS = 'cc_access'
const REFRESH = 'cc_refresh'
const CAFE = 'cc_cafe'

export const tokens = {
  get access() { return localStorage.getItem(ACCESS) },
  get refresh() { return localStorage.getItem(REFRESH) },
  set(access, refresh) {
    if (access) localStorage.setItem(ACCESS, access)
    if (refresh) localStorage.setItem(REFRESH, refresh)
  },
  clear() { localStorage.removeItem(ACCESS); localStorage.removeItem(REFRESH) },
}

export const currentCafe = {
  get: () => localStorage.getItem(CAFE),
  set: (slug) => (slug ? localStorage.setItem(CAFE, slug) : localStorage.removeItem(CAFE)),
}

export class ApiError extends Error {
  constructor(message, status, data) {
    super(message)
    this.status = status
    this.data = data || {}
    this.code = this.data.code
    this.errors = this.data.errors || (typeof this.data === 'object' && !this.data.detail ? this.data : null)
  }
  get isUpgrade() { return this.code === 'upgrade_required' }
}

let refreshing = null
async function refreshAccess() {
  if (!tokens.refresh) return false
  if (!refreshing) {
    refreshing = fetch('/api/auth/refresh/', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh: tokens.refresh }),
    }).then(async (r) => {
      if (!r.ok) { tokens.clear(); return false }
      const d = await r.json()
      tokens.set(d.access, d.refresh)
      return true
    }).finally(() => { setTimeout(() => { refreshing = null }, 0) })
  }
  return refreshing
}

function messageFrom(data, status) {
  if (!data) return `Request failed (${status})`
  if (typeof data === 'string') return data
  if (data.detail) return typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail)
  const first = Object.entries(data).find(([k]) => k !== 'code')
  if (first) {
    const v = Array.isArray(first[1]) ? first[1][0] : first[1]
    return `${first[0].replace(/_/g, ' ')}: ${typeof v === 'string' ? v : JSON.stringify(v)}`
  }
  return `Request failed (${status})`
}

export async function api(path, { method = 'GET', body, params, cafe = true, auth = true, raw = false, headers = {} } = {}) {
  let url = path.startsWith('/api') ? path : `/api${path}`
  if (params) {
    const q = new URLSearchParams()
    Object.entries(params).forEach(([k, v]) => { if (v !== undefined && v !== null && v !== '') q.append(k, v) })
    const s = q.toString()
    if (s) url += (url.includes('?') ? '&' : '?') + s
  }
  const isForm = body instanceof FormData
  const make = () => {
    const h = { Accept: 'application/json', ...headers }
    if (!isForm && body !== undefined) h['Content-Type'] = 'application/json'
    if (auth && tokens.access) h.Authorization = `Bearer ${tokens.access}`
    if (cafe && currentCafe.get()) h['X-Cafe'] = currentCafe.get()
    return fetch(url, { method, headers: h, body: isForm ? body : body !== undefined ? JSON.stringify(body) : undefined })
  }
  let res
  try {
    res = await make()
  } catch {
    throw new ApiError('Cannot reach the server. Check that the backend is running and your internet connection.', 0)
  }
  if (res.status === 401 && auth && tokens.refresh) {
    if (await refreshAccess()) res = await make()
  }
  if (res.status === 401 && auth) {
    tokens.clear()
    window.dispatchEvent(new Event('cc:logout'))
  }
  if (raw) return res
  if (res.status === 204) return null
  const ct = res.headers.get('content-type') || ''
  const data = ct.includes('application/json') ? await res.json() : await res.text()
  if (!res.ok) throw new ApiError(messageFrom(data, res.status), res.status, typeof data === 'object' ? data : { detail: data })
  return data
}

export const get = (p, params, opts) => api(p, { params, ...opts })
export const post = (p, body, opts) => api(p, { method: 'POST', body, ...opts })
export const patch = (p, body, opts) => api(p, { method: 'PATCH', body, ...opts })
export const del = (p, opts) => api(p, { method: 'DELETE', ...opts })

export function idemKey() {
  return (crypto.randomUUID ? crypto.randomUUID() : String(Date.now()) + Math.random()).slice(0, 40)
}

// Download/open a protected file (e.g. payment proof) with the JWT header.
export async function openProtectedFile(path) {
  const res = await api(path, { raw: true })
  if (!res.ok) throw new ApiError('Could not open file', res.status)
  const blob = await res.blob()
  window.open(URL.createObjectURL(blob), '_blank', 'noopener')
}
