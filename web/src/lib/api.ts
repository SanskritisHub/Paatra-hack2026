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
  /** Document check (after the results): accept the note about photos, then upload, remove, use a document's age. */
  acceptDocNotice(): Promise<TurnResponse>
  uploadDocument(image: Blob, filename: string, memberId: string): Promise<TurnResponse>
  deleteDocument(id: string): Promise<TurnResponse>
  useDocumentAge(memberId: string): Promise<TurnResponse>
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
  acceptDocNotice: () => request<TurnResponse>('/documents/notice', { method: 'POST' }),
  uploadDocument: (image, filename, memberId) => {
    const form = new FormData()
    form.append('member_id', memberId)
    form.append('image', image, filename)
    // Reading a photo takes a few seconds; allow for a slow upload on a phone network too.
    return request<TurnResponse>('/documents', { method: 'POST', body: form }, 60_000)
  },
  deleteDocument: (id) => request<TurnResponse>(`/documents/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  useDocumentAge: (memberId) =>
    request<TurnResponse>('/documents/use-age', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ member_id: memberId }),
    }),
}

export const isMock = import.meta.env.VITE_MOCK === 'true'

export const api: PaatraApi = isMock ? mockApi : realApi
