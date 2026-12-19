import { useCallback, useEffect, useRef, useState } from 'react'

export const MAX_RECORDING_MS = 30_000
const MIN_RECORDING_MS = 600

export type RecorderStatus = 'idle' | 'requesting' | 'recording' | 'denied' | 'no-mic' | 'unsupported' | 'too-short' | 'error'

const MIME_CANDIDATES = ['audio/webm;codecs=opus', 'audio/ogg;codecs=opus', 'audio/webm', 'audio/ogg', 'audio/mp4']

function pickMimeType(): string | undefined {
  if (typeof MediaRecorder === 'undefined' || typeof MediaRecorder.isTypeSupported !== 'function') return undefined
  return MIME_CANDIDATES.find((t) => MediaRecorder.isTypeSupported(t))
}

function extensionFor(mime: string): string {
  if (mime.includes('ogg')) return 'ogg'
  if (mime.includes('mp4')) return 'm4a'
  if (mime.includes('wav')) return 'wav'
  return 'webm'
}

/**
 * Press-to-start / press-to-stop voice recorder with a hard 30 s limit.
 * Audio stays in memory only until it is uploaded; nothing is written to storage.
 */
export function useRecorder(onComplete: (audio: Blob, filename: string) => void) {
  const [status, setStatus] = useState<RecorderStatus>('idle')
  const [remainingMs, setRemainingMs] = useState(MAX_RECORDING_MS)
  const recorderRef = useRef<MediaRecorder | null>(null)
  const streamRef = useRef<MediaStream | null>(null)
  const timersRef = useRef<number[]>([])
  const startedAtRef = useRef(0)
  const discardRef = useRef(false)
  const onCompleteRef = useRef(onComplete)

  useEffect(() => {
    onCompleteRef.current = onComplete
  }, [onComplete])

  const clearTimers = useCallback(() => {
    timersRef.current.forEach((t) => window.clearTimeout(t))
    timersRef.current = []
  }, [])

  const releaseStream = useCallback(() => {
    streamRef.current?.getTracks().forEach((t) => t.stop())
    streamRef.current = null
  }, [])

  const stop = useCallback(() => {
    const rec = recorderRef.current
    if (rec && rec.state !== 'inactive') rec.stop()
  }, [])

  const start = useCallback(async () => {
    if (recorderRef.current && recorderRef.current.state !== 'inactive') return
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') {
      setStatus('unsupported')
      return
    }
    setStatus('requesting')
    let stream: MediaStream
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      })
    } catch (err) {
      const name = err instanceof DOMException ? err.name : ''
      setStatus(name === 'NotAllowedError' || name === 'SecurityError' ? 'denied' : name === 'NotFoundError' ? 'no-mic' : 'error')
      return
    }

    const mimeType = pickMimeType()
    let rec: MediaRecorder
    try {
      rec = new MediaRecorder(stream, { ...(mimeType ? { mimeType } : {}), audioBitsPerSecond: 32_000 })
    } catch {
      stream.getTracks().forEach((t) => t.stop())
      setStatus('unsupported')
      return
    }

    streamRef.current = stream
    recorderRef.current = rec
    discardRef.current = false
    const chunks: Blob[] = []
    rec.ondataavailable = (e) => {
      if (e.data.size > 0) chunks.push(e.data)
    }
    rec.onstop = () => {
      clearTimers()
      releaseStream()
      recorderRef.current = null
      const elapsed = performance.now() - startedAtRef.current
      if (discardRef.current) {
        setStatus('idle')
        return
      }
      const type = rec.mimeType || mimeType || 'audio/webm'
      const blob = new Blob(chunks, { type })
      if (elapsed < MIN_RECORDING_MS || blob.size === 0) {
        setStatus('too-short')
        return
      }
      setStatus('idle')
      onCompleteRef.current(blob, `voice.${extensionFor(type)}`)
    }

    startedAtRef.current = performance.now()
    setRemainingMs(MAX_RECORDING_MS)
    rec.start()
    setStatus('recording')

    // Auto-stop at 30 s, and tick the visible countdown once a second.
    timersRef.current.push(window.setTimeout(() => stop(), MAX_RECORDING_MS))
    for (let s = 1; s <= MAX_RECORDING_MS / 1000; s++) {
      timersRef.current.push(window.setTimeout(() => setRemainingMs(MAX_RECORDING_MS - s * 1000), s * 1000))
    }
  }, [clearTimers, releaseStream, stop])

  const toggle = useCallback(() => {
    if (recorderRef.current && recorderRef.current.state === 'recording') stop()
    else void start()
  }, [start, stop])

  // Leaving the question (or unmounting) discards an unfinished recording and frees the mic.
  useEffect(
    () => () => {
      discardRef.current = true
      clearTimers()
      const rec = recorderRef.current
      if (rec && rec.state !== 'inactive') rec.stop()
      releaseStream()
    },
    [clearTimers, releaseStream],
  )

  return { status, remainingMs, toggle, isRecording: status === 'recording' }
}
