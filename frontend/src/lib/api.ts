async function request<T>(method: string, url: string, body?: unknown): Promise<T> {
  const opts: RequestInit = { method, headers: {} }
  if (body !== undefined) {
    opts.headers = { 'Content-Type': 'application/json' }
    opts.body = JSON.stringify(body)
  }
  const res = await fetch(url, opts)
  const text = await res.text()
  let data: any = {}
  try {
    data = text ? JSON.parse(text) : {}
  } catch {
    data = { detail: text }
  }
  if (!res.ok) {
    throw new Error(data?.detail || data?.message || `HTTP ${res.status}`)
  }
  return data as T
}

export const api = {
  get: <T>(url: string) => request<T>('GET', url),
  post: <T>(url: string, body?: unknown) => request<T>('POST', url, body),
  put: <T>(url: string, body?: unknown) => request<T>('PUT', url, body),
  patch: <T>(url: string, body?: unknown) => request<T>('PATCH', url, body),
  del: <T>(url: string) => request<T>('DELETE', url),
  upload: async <T>(url: string, file: File): Promise<T> => {
    const fd = new FormData()
    fd.append('file', file)
    const res = await fetch(url, { method: 'POST', body: fd })
    const data = await res.json().catch(() => ({}))
    if (!res.ok) throw new Error(data?.detail || `HTTP ${res.status}`)
    return data as T
  },
}

export function formatVnd(n: number): string {
  return new Intl.NumberFormat('vi-VN').format(Math.round(n || 0)) + ' đ'
}

export function formatUsd(n: number): string {
  if (!n) return '$0.00'
  if (n < 0.01) return '$' + n.toFixed(5)
  return '$' + n.toFixed(4)
}

export function formatUptime(sec: number): string {
  const s = Math.max(0, Math.floor(sec || 0))
  const h = Math.floor(s / 3600)
  const m = Math.floor((s % 3600) / 60)
  const r = s % 60
  const pad = (x: number) => String(x).padStart(2, '0')
  return h > 0 ? `${pad(h)}:${pad(m)}:${pad(r)}` : `${pad(m)}:${pad(r)}`
}

export function formatClock(ts: number): string {
  if (!ts) return ''
  const d = new Date(ts * 1000)
  return d.toLocaleTimeString('vi-VN', { hour12: false })
}

export function formatNum(n: number): string {
  return new Intl.NumberFormat('vi-VN').format(Math.round(n || 0))
}

export function getStageUrl(): string {
  const origin = window.location.origin
  // In Vite dev server, OBS should still point to the FastAPI port 8765 if available
  if (origin.includes(':5173')) {
    return 'http://127.0.0.1:8765/stage'
  }
  return `${origin}/stage`
}

export function getWsUrl(): string {
  const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
  return `${proto}//${window.location.host}/ws`
}
