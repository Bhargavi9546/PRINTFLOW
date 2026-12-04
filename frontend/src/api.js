// Small fetch wrapper. All requests go to /api (proxied to FastAPI by Vite).
const BASE = import.meta.env.VITE_API_URL || ''

export class ApiError extends Error {
  constructor(message, status, data) { super(message); this.status = status; this.data = data }
}

export function getToken() { return localStorage.getItem('pf_owner_token') }
export function getCustomerToken() { return localStorage.getItem('pf_customer_token') }
export function setCustomerToken(t) { t ? localStorage.setItem('pf_customer_token', t) : localStorage.removeItem('pf_customer_token') }
export function setToken(t) { t ? localStorage.setItem('pf_owner_token', t) : localStorage.removeItem('pf_owner_token') }

export async function api(path, { method = 'GET', body, auth = false, form } = {}) {
  const headers = {}
  if (body) headers['Content-Type'] = 'application/json'
  // auth: true = owner/staff token, 'customer' = customer account token (kept separately)
  const tok = auth === 'customer' ? getCustomerToken() : auth ? getToken() : null
  if (tok) headers.Authorization = `Bearer ${tok}`
  let res
  try {
    res = await fetch(BASE + path, { method, headers, body: form || (body ? JSON.stringify(body) : undefined) })
  } catch {
    throw new ApiError('Cannot reach the server. Is the backend running on port 8000?', 0)
  }
  const data = await res.json().catch(() => ({}))
  if (!res.ok) {
    if (res.status === 401 && auth === 'customer') { setCustomerToken(null); window.dispatchEvent(new Event('pf-customer-logout')) }
    else if (res.status === 401 && auth) { setToken(null); window.dispatchEvent(new Event('pf-logout')) }
    const d = data.detail
    const msg = typeof d === 'string' ? d : d?.message || (Array.isArray(d) ? d.map(e => e.msg).join(', ') : 'Request failed')
    throw new ApiError(msg, res.status, d)
  }
  return data
}

export const inr = (n) => n == null ? '—' : '₹' + Number(n).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
export const fmtDate = (d) => d ? new Date(d.length === 10 ? d + 'T00:00:00' : d).toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric' }) : '—'
export const fmtTime = (d) => d ? new Date(d).toLocaleString('en-IN', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' }) : '—'

// Download a protected file (e.g. invoice PDF) with the right login token
export async function downloadFile(path, auth, filename) {
  const tok = auth === 'customer' ? getCustomerToken() : getToken()
  const res = await fetch(BASE + path, { headers: tok ? { Authorization: `Bearer ${tok}` } : {} })
  if (!res.ok) { const d = await res.json().catch(() => ({})); throw new ApiError(d.detail || 'Download failed', res.status) }
  const blob = await res.blob()
  const url = URL.createObjectURL(blob)
  const a = Object.assign(document.createElement('a'), { href: url, download: filename || 'download' })
  document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(url), 2000)
}
