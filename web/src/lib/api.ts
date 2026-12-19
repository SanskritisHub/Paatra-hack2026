import type { TurnRequest, TurnResponse, VoicePreview } from './api-types'
import { ApiError } from './api-error'
import { mockApi } from './mock-api'

export { ApiError }

export interface PaatraApi {
  startSession(): Promise<TurnResponse>
  sendTurn(req: TurnRequest): Promise<TurnResponse>
  sendVoice(audio: Blob, filename: string): Promise<TurnResponse>
  /** Hear a spoken answer and say what it would fill in, without sending it. */
  previewVoice(audio: Blob, filename: string): Promise<VoicePreview>
  deleteSession(): Promise<{ deleted: true }>
}

const BASE = '/api/v1/paatra'

function readDetail(body: unknown): string | null {
  if (!body || typeof body !== 'object') return null
  const detail = (body as { detail?: unknown }).detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    // FastAPI validation errors: [{ msg, loc, ... }]
    const msgs = detail
      .map((d) => (d && typeof d === 'object' && 'msg' in d ? String((d as { msg: unknown }).msg) : null))
      .filter(Boolean)
    return msgs.length ? msgs.join('; ') : null
  }
  return null
}

async function request<T>(path: string, init: RequestInit, timeoutMs = 30_000): Promise<T> {
  const controller = new AbortController()
  const timer = window.setTimeout(() => controller.abort(), timeoutMs)
  let res: Response
  try {
    res = await fetch(`${BASE}${path}`, {
      ...init,
      credentials: 'include',
      signal: controller.signal,
      headers: { Accept: 'application/json', ...init.headers },
    })
  } catch (err) {
    const timedOut = err instanceof DOMException && err.name === 'AbortError'
    throw new ApiError(timedOut ? 'timeout' : 'network', 0, null)
  } finally {
    window.clearTimeout(timer)
  }

  const requestId = res.headers.get('X-Request-ID')
  let body: unknown = null
  try {
    body = await res.json()
  } catch {
    body = null
  }

  if (!res.ok) {
    const bodyId =
      body && typeof body === 'object' && 'request_id' in body ? String((body as { request_id: unknown }).request_id) : null
    throw new ApiError(`HTTP ${res.status}`, res.status, requestId ?? bodyId, readDetail(body))
  }
  if (body === null) throw new ApiError('invalid JSON', res.status, requestId)
  return body as T
}

const realApi: PaatraApi = {
  startSession: () => request<TurnResponse>('/session', { method: 'POST' }),
  sendTurn: (req) =>
    request<TurnResponse>('/turn', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(req),
    }),
  sendVoice: (audio, filename) => {
    const form = new FormData()
    form.append('audio', audio, filename)
    // STT + extraction + TTS can take a while: allow longer than a plain turn.
    return request<TurnResponse>('/voice', { method: 'POST', body: form }, 60_000)
  },
  previewVoice: (audio, filename) => {
    const form = new FormData()
    form.append('audio', audio, filename)
    return request<VoicePreview>('/voice/preview', { method: 'POST', body: form }, 60_000)
  },
  deleteSession: () => request<{ deleted: true }>('/session', { method: 'DELETE' }),
}

export const isMock = import.meta.env.VITE_MOCK === 'true'

export const api: PaatraApi = isMock ? mockApi : realApi
