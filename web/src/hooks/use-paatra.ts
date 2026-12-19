import { useCallback, useEffect, useRef, useState } from 'react'
import { toast } from 'sonner'
import { api } from '@/lib/api'
import { ApiError } from '@/lib/api-error'
import type {
  ChatMessage,
  ConversationState,
  DebugInfo,
  DebugTurn,
  DocumentCheck,
  DocumentsState,
  InputSpec,
  Progress,
  Results,
  TurnRequest,
  TurnResponse,
  VoicePreview,
} from '@/lib/api-types'
import { audioPlayer } from '@/lib/audio-player'
import { dismissError, notifyError } from '@/lib/notify'

export type Pending = 'idle' | 'turn' | 'voice' | 'delete' | 'document'

export interface Conversation {
  status: 'booting' | 'ready' | 'boot-error'
  state: ConversationState | null
  messages: ChatMessage[]
  input: InputSpec
  progress: Progress | null
  results: Results | null
  /** Document check (shown under the results). */
  documents: DocumentsState | null
  /** What the last uploaded photo showed; cleared by any other action. */
  documentCheck: DocumentCheck | null
  /** The last answer can be taken back ("Back" button). */
  canUndo: boolean
  debug: DebugInfo | null
  /** Changes whenever a new question is asked; the input area re-mounts on change. */
  questionKey: string
  /** First new bot message of the last response: scroll target. */
  scrollTargetId: string | null
  /** Text of new bot messages, for the aria-live announcer. */
  announcement: string
  lastRequestId: string | null
}

const INITIAL: Conversation = {
  status: 'booting',
  state: null,
  messages: [],
  input: { kind: 'none' },
  progress: null,
  results: null,
  documents: null,
  documentCheck: null,
  canUndo: false,
  debug: null,
  questionKey: 'boot',
  scrollTargetId: null,
  announcement: '',
  lastRequestId: null,
}

const turnKey = (t: DebugTurn) => `${t.request_id}|${t.stage}|${t.at}`

/** The server may send the full session list or just this request's turns: merge without duplicates. */
function mergeDebug(prev: DebugInfo | null, next: DebugInfo): DebugInfo {
  if (!prev) return next
  const seen = new Set(prev.turns.map(turnKey))
  const turns = [...prev.turns, ...next.turns.filter((t) => !seen.has(turnKey(t)))]
  return { ...next, turns }
}

function applyResponse(prev: Conversation, res: TurnResponse, replace: boolean): Conversation {
  const known = new Set(replace ? [] : prev.messages.map((m) => m.id))
  const fresh = res.messages.filter((m) => !known.has(m.id))
  const bots = fresh.filter((m) => m.role === 'bot')
  const lastBot = bots[bots.length - 1]
  return {
    status: 'ready',
    state: res.state,
    messages: replace ? res.messages : [...prev.messages, ...fresh],
    input: res.input,
    progress: res.progress,
    results: res.results,
    documents: res.documents ?? null,
    documentCheck: res.document_check ?? null,
    canUndo: res.can_undo ?? false,
    debug: replace ? res.debug : mergeDebug(prev.debug, res.debug),
    questionKey: lastBot ? lastBot.id : `${prev.questionKey}+`,
    scrollTargetId: replace ? null : (bots[0]?.id ?? fresh[0]?.id ?? null),
    announcement: bots.map((m) => [m.text_hi, m.text_en].filter(Boolean).join('. ')).join(' '),
    lastRequestId: res.request_id,
  }
}

/** A host that sleeps when idle (Railway's free plan) can answer 502–504, or drop the connection, while it
 *  wakes. Starting a session is safe to repeat, so retry that a few times before showing an error. */
async function startWithWakeRetry(tries = 4, waitMs = 4000): Promise<TurnResponse> {
  for (let attempt = 1; ; attempt++) {
    try {
      return await api.startSession()
    } catch (err) {
      const waking = err instanceof ApiError && ([502, 503, 504].includes(err.status) || err.message === 'network')
      if (!waking || attempt >= tries) throw err
      await new Promise((resolve) => window.setTimeout(resolve, waitMs))
    }
  }
}

export function usePaatra() {
  const [conv, setConv] = useState<Conversation>(INITIAL)
  const [pending, setPending] = useState<Pending>('idle')
  const busyRef = useRef(false)
  const startedRef = useRef(false)

  const start = useCallback(async function startSession(): Promise<void> {
    setConv((c) => ({ ...c, status: c.messages.length ? c.status : 'booting' }))
    try {
      const res = await startWithWakeRetry()
      dismissError()
      setConv((c) => applyResponse(c, res, true))
    } catch (err) {
      setConv((c) => ({ ...c, status: 'boot-error' }))
      notifyError(err, () => void startSession())
    }
  }, [])

  useEffect(() => {
    if (startedRef.current) return // StrictMode runs effects twice in dev: start only one session
    startedRef.current = true
    void start()
  }, [start])

  const run = useCallback(
    async function runOp(
      kind: Exclude<Pending, 'idle' | 'delete'>,
      op: () => Promise<TurnResponse>,
      photo = false,
    ): Promise<boolean> {
      if (busyRef.current) return false
      busyRef.current = true
      setPending(kind)
      try {
        const res = await op()
        dismissError()
        setConv((c) => applyResponse(c, res, false))
        return true
      } catch (err) {
        if (err instanceof ApiError && err.isSessionLost) {
          toast('बातचीत का समय खत्म हो गया, नई शुरुआत कर रहे हैं · Session expired, starting again')
          void start()
        } else {
          // Input components keep their own state, so nothing typed is lost.
          notifyError(err, () => void runOp(kind, op, photo), photo ? 'photo' : 'answer')
        }
        return false
      } finally {
        busyRef.current = false
        setPending('idle')
      }
    },
    [start],
  )

  const send = useCallback((req: TurnRequest) => run('turn', () => api.sendTurn(req)), [run])

  /** Take back the last answer and ask that question again (the same as typing "वापस"). */
  const back = useCallback(() => run('turn', () => api.sendTurn({ kind: 'text', text: 'वापस' })), [run])

  const sendVoice = useCallback(
    (audio: Blob, filename: string) => run('voice', () => api.sendVoice(audio, filename)),
    [run],
  )

  /** Hear a spoken answer and return what it would fill in. Nothing is sent; null on failure (a toast explains). */
  const previewVoice = useCallback(async (audio: Blob, filename: string): Promise<VoicePreview | null> => {
    try {
      const res = await api.previewVoice(audio, filename)
      dismissError()
      return res
    } catch (err) {
      if (err instanceof ApiError && err.isSessionLost) void start()
      else notifyError(err)
      return null
    }
  }, [start])

  const deleteData = useCallback(async function deleteAll(): Promise<boolean> {
    if (busyRef.current) return false
    busyRef.current = true
    setPending('delete')
    try {
      await api.deleteSession()
    } catch (err) {
      // Never pretend data is gone when the server did not confirm it.
      notifyError(err, () => void deleteAll())
      return false
    } finally {
      busyRef.current = false
      setPending('idle')
    }
    audioPlayer.stop()
    setConv(INITIAL)
    toast.success('आपका डेटा मिटा दिया गया · Your data has been deleted', {
      description: 'नई बातचीत शुरू हो रही है। · Starting a fresh conversation.',
    })
    await start()
    return true
  }, [start])

  const acceptDocNotice = useCallback(() => run('document', () => api.acceptDocNotice()), [run])

  /** Check one document photo for one family member. */
  const uploadDocument = useCallback(
    (image: Blob, filename: string, memberId: string) =>
      run('document', () => api.uploadDocument(image, filename, memberId), true),
    [run],
  )

  const deleteDocument = useCallback((id: string) => run('document', () => api.deleteDocument(id)), [run])

  /** Use the age printed on a checked document; the rules run again (and may ask more questions). */
  const useDocumentAge = useCallback((memberId: string) => run('turn', () => api.useDocumentAge(memberId)), [run])

  return {
    conv,
    pending,
    send,
    back,
    sendVoice,
    previewVoice,
    deleteData,
    retryStart: start,
    documents: { acceptNotice: acceptDocNotice, upload: uploadDocument, remove: deleteDocument, useAge: useDocumentAge },
  }
}
