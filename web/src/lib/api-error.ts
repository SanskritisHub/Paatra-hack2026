/** Every failure the UI sees. status 0 = network / timeout (no HTTP response). */
export class ApiError extends Error {
  readonly status: number
  readonly requestId: string | null
  readonly detail: string | null

  constructor(message: string, status: number, requestId: string | null, detail: string | null = null) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.requestId = requestId
    this.detail = detail
  }

  get isRetryable() {
    return this.status === 0 || this.status === 408 || this.status === 429 || this.status >= 500
  }

  get isSessionLost() {
    return this.status === 401 || this.status === 404 || this.status === 410
  }
}
