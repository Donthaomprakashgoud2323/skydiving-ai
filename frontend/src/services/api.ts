const TOKEN_KEY = 'skydiving_ai_token'
const API_BASE = '/api'

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_KEY)
}

export function setStoredToken(token: string | null): void {
  if (token) {
    localStorage.setItem(TOKEN_KEY, token)
  } else {
    localStorage.removeItem(TOKEN_KEY)
  }
}

export class ApiError extends Error {
  status: number
  constructor(message: string, status: number) {
    super(message)
    this.status = status
  }
}

export async function apiRequest<T = any>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const token = getStoredToken()
  const headers: Record<string, string> = {
    ...(options.headers as Record<string, string>),
  }
  if (!(options.body instanceof FormData) && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json'
  }
  if (token) {
    headers['Authorization'] = `Bearer ${token}`
  }

  const resp = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  })

  if (!resp.ok) {
    let detail = `Request failed (HTTP ${resp.status})`
    try {
      const data = await resp.json()
      if (data?.detail) detail = typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail)
    } catch {
      // ignore json error
    }
    throw new ApiError(detail, resp.status)
  }

  if (resp.status === 204) return undefined as T
  return resp.json()
}

export interface StreamHandlers {
  onMeta?: (data: any) => void
  onStatus?: (data: any) => void
  onRouting?: (data: any) => void
  onTool?: (data: any) => void
  onToken?: (delta: string) => void
  onDone?: (data: any) => void
  onError?: (msg: string) => void
}

export async function streamChat(
  body: {
    conversation_id?: string | null
    message: string
    agent?: string
    model?: string | null
    voice_mode?: boolean
    attachments?: any[]
  },
  handlers: StreamHandlers,
  signal?: AbortSignal
): Promise<void> {
  const token = getStoredToken()
  const resp = await fetch(`${API_BASE}/chat/stream`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(body),
    signal,
  })

  if (!resp.ok || !resp.body) {
    let msg = `Stream error (HTTP ${resp.status})`
    try {
      const d = await resp.json()
      if (d?.detail) msg = d.detail
    } catch {
      // ignore
    }
    handlers.onError?.(msg)
    return
  }

  const reader = resp.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''

  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const parts = buffer.split('\n\n')
    buffer = parts.pop() || ''

    for (const part of parts) {
      let eventType = 'message'
      let dataStr = ''
      for (const line of part.split('\n')) {
        if (line.startsWith('event:')) eventType = line.slice(6).trim()
        else if (line.startsWith('data:')) dataStr += line.slice(5).trim()
      }
      if (!dataStr) continue
      try {
        const parsed = JSON.parse(dataStr)
        if (eventType === 'meta') handlers.onMeta?.(parsed)
        else if (eventType === 'status') handlers.onStatus?.(parsed)
        else if (eventType === 'routing') handlers.onRouting?.(parsed)
        else if (eventType === 'tool') handlers.onTool?.(parsed)
        else if (eventType === 'token') handlers.onToken?.(parsed.delta || '')
        else if (eventType === 'done') handlers.onDone?.(parsed)
        else if (eventType === 'error') handlers.onError?.(parsed.message || 'Unknown error')
      } catch {
        // ignore malformed chunk
      }
    }
  }
}
